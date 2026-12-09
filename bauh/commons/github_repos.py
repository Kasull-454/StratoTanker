"""
The GitHub repositories added in the settings (AppImage and Flatpak tabs): the package installed from the releases of
each one is kept up to date with them (while the repository is enabled).

~/.config/bauh/github_repos.json: [{repo: 'owner/name', kind: 'appimage' | 'flatpak', enabled, package, tag, asset}]
 - package: the AppImage name or the Flatpak app id installed from it (None: not installed)
 - tag / asset: the release and the file installed (the next releases are matched with this file name)
"""
import json
import logging
import os
import platform
import re
import time
from threading import Lock
from typing import Optional, List, Tuple, Dict

from bauh.api.paths import CACHE_DIR, CONFIG_DIR

FILE = f'{CONFIG_DIR}/github_repos.json'
CACHE_FILE = f'{CACHE_DIR}/github_releases.json'  # the window and each check of the tray icon are different processes
KINDS = {'appimage': ('.appimage',), 'flatpak': ('.flatpak',)}
OTHER_ARCHS = {'x86_64': ('aarch64', 'arm64', 'armhf', 'armv7', 'arm32', 'i386', 'i686', 'ppc64', 's390x'),
               'aarch64': ('x86_64', 'amd64', 'x64', 'i386', 'i686', 'armhf', 'armv7')}
RE_GITHUB_REPO = re.compile(r'^(?:https?://)?(?:www\.)?(?:github\.com/)?([\w.\-]+)/([\w.\-]+?)(?:\.git)?/?(?:[#?].*)?$')
CACHE_SECONDS = 30 * 60

_lock = Lock()
_cache_lock = Lock()


def parse(text: str) -> Optional[str]:
    """ 'owner/repo' from 'owner/repo' or a GitHub URL """
    match = RE_GITHUB_REPO.match((text or '').strip())

    if match and match.group(1).lower() not in ('http:', 'https:'):
        return f'{match.group(1)}/{match.group(2)}'


def for_machine(name: str, machine: Optional[str] = None) -> bool:
    tokens = set(re.split(r'[^a-z0-9]+', name.lower()))
    return not any(arch in tokens for arch in OTHER_ARCHS.get(machine or platform.machine(), ()))


def is_asset_of(kind: str, name: str, machine: Optional[str] = None) -> bool:
    """ a release file of this kind (AppImage / Flatpak bundle) built for this machine """
    return name.lower().endswith(KINDS[kind]) and for_machine(name, machine)


def _stem(name: str) -> str:
    """ the file name without its version numbers: 'App-1.2.3-x86_64.AppImage' -> 'app--x86_64.appimage' """
    return re.sub(r'v?\d+(?:[._]\d+)*', '', name.lower())


# ------------------------------------------------------------------ the list
def read() -> List[dict]:
    try:
        with open(FILE) as f:
            data = json.load(f)

        return [e for e in data if isinstance(e, dict) and e.get('repo') and e.get('kind') in KINDS]
    except FileNotFoundError:
        return []
    except Exception:
        logging.getLogger(__name__).exception(f"Could not read {FILE}")
        return []


def write(entries: List[dict]):
    os.makedirs(os.path.dirname(FILE), exist_ok=True)

    with open(FILE, 'w') as f:
        json.dump(entries, f, indent=2)


def of_kind(kind: str) -> List[dict]:
    return [e for e in read() if e['kind'] == kind]


def _change(repo: str, kind: str, **values) -> bool:
    with _lock:
        entries = read()

        for entry in entries:
            if entry['repo'].lower() == repo.lower() and entry['kind'] == kind:
                entry.update(values)
                write(entries)
                return True

    return False


def add(repo: str, kind: str) -> bool:
    """ False if it is already there """
    with _lock:
        entries = read()

        if any(e['repo'].lower() == repo.lower() and e['kind'] == kind for e in entries):
            return False

        entries.append({'repo': repo, 'kind': kind, 'enabled': True, 'package': None, 'tag': None, 'asset': None})
        write(entries)
        return True


def remove(repo: str, kind: str):
    with _lock:
        write([e for e in read() if not (e['repo'].lower() == repo.lower() and e['kind'] == kind)])


def set_enabled(repo: str, kind: str, enabled: bool):
    _change(repo, kind, enabled=bool(enabled))


def installed(repo: str, kind: str, package: str, tag: Optional[str], asset: Optional[str]):
    """ the package was installed from this repository (it is added to the list if missing) """
    add(repo, kind)
    _change(repo, kind, package=package, tag=tag, asset=asset)


def upgraded(kind: str, package: str, tag: Optional[str], asset: Optional[str] = None):
    """ the package of a repository was updated to this release """
    for entry in read():
        if entry['kind'] == kind and entry.get('package') == package:
            values = {'tag': tag}

            if asset:
                values['asset'] = asset

            _change(entry['repo'], kind, **values)


# ------------------------------------------------------------------ the releases
def _read_cache() -> Dict[str, list]:
    """ {repo: [time, tag, assets]}, only the ones still valid """
    now = time.time()

    try:
        with open(CACHE_FILE) as f:
            return {repo: entry for repo, entry in json.load(f).items() if 0 <= now - entry[0] < CACHE_SECONDS}
    except FileNotFoundError:
        return {}
    except Exception:  # not valid: read again from GitHub
        return {}


def _write_cache(repo: str, tag: Optional[str], assets: List[dict]):
    with _cache_lock:
        try:
            cache = _read_cache()
            cache[repo] = [time.time(), tag, [{'name': a.get('name'), 'browser_download_url': a.get('browser_download_url'),
                                               'size': a.get('size')} for a in assets]]
            os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
            temp = f'{CACHE_FILE}.{os.getpid()}'

            with open(temp, 'w') as f:
                json.dump(cache, f)

            os.replace(temp, CACHE_FILE)
        except OSError:
            logging.getLogger(__name__).warning(f"Could not write {CACHE_FILE}")


def releases(repo: str, http_client, use_cache: bool = True) -> Tuple[Optional[str], List[dict]]:
    """ (tag, assets) of the latest release with assets (published, not a draft) """
    cached = _read_cache().get(repo.lower()) if use_cache else None

    if cached:
        return cached[1], cached[2]

    headers = {'Accept': 'application/vnd.github+json'}
    found = [http_client.get_json(f'https://api.github.com/repos/{repo}/releases/latest', headers=headers)]
    found.extend(http_client.get_json(f'https://api.github.com/repos/{repo}/releases?per_page=10', headers=headers)
                 or [])
    tag, assets = None, []

    for release in found:
        if isinstance(release, dict) and not release.get('draft') and release.get('assets'):
            tag, assets = release.get('tag_name'), release['assets']
            break

    _write_cache(repo.lower(), tag, assets)
    return tag, assets


def pick_asset(kind: str, assets: List[dict], previous: Optional[str]) -> Optional[dict]:
    """ the file of a new release that matches the one installed (or the first one of this kind) """
    candidates = [a for a in assets if is_asset_of(kind, a.get('name', ''))]

    if previous:
        same = [a for a in candidates if _stem(a['name']) == _stem(previous)]

        if same:
            return same[0]

    return candidates[0] if candidates else None


def updates(kind: str, http_client) -> Dict[str, Tuple[str, str, str]]:
    """ {package: (new tag, download url, file name)} of the enabled repositories with a new release """
    res = {}

    for entry in of_kind(kind):
        if not entry.get('enabled', True) or not entry.get('package'):
            continue

        try:
            tag, assets = releases(entry['repo'], http_client)
        except Exception:
            logging.getLogger(__name__).warning(f"Could not read the releases of {entry['repo']}")
            continue

        if tag and tag != entry.get('tag'):
            asset = pick_asset(kind, assets, entry.get('asset'))

            if asset and asset.get('browser_download_url'):
                res[entry['package']] = (tag, asset['browser_download_url'], asset['name'])

    return res
