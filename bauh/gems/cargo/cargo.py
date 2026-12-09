"""
'cargo install' (Rust programs published on crates.io) and the crates.io API.
"""
import json
import os
import re
import shutil
from typing import List, Optional, Dict, Iterable, Tuple

from bauh.api.http import HttpClient
from bauh.commons.system import SimpleProcess

CRATES_API = 'https://crates.io/api/v1'
# crates.io asks API clients to identify themselves: https://crates.io/data-access
HEADERS = {'User-Agent': 'bauh (https://github.com/vinifmor/bauh)'}
RE_INSTALL_KEY = re.compile(r'^(\S+) (\S+) \((\w+)\+(.+)\)$')
IDS_PER_REQUEST = 50


def get_home() -> str:
    return os.getenv('CARGO_HOME') or os.path.expanduser('~/.cargo')


def get_bin_dir() -> str:
    return f'{get_home()}/bin'


def get_path() -> Optional[str]:
    path = shutil.which('cargo')

    if path:
        return path

    path = f'{get_bin_dir()}/cargo'
    return path if os.path.isfile(path) else None


def parse_install_key(key: str) -> Optional[Tuple[str, str, str, str]]:
    """
    '.crates2.json' keys: 'name version (source_kind+url)'.
    :return: name, version, source kind ('registry', 'git' or 'path') and url
    """
    match = RE_INSTALL_KEY.match(key.strip())
    return match.groups() if match else None


def parse_crates2(content: str) -> List[dict]:
    try:
        installs = (json.loads(content) or {}).get('installs') or {}
    except json.JSONDecodeError:
        return []

    res = []
    for key, data in installs.items():
        parsed = parse_install_key(key)

        if parsed:
            name, version, kind, url = parsed
            res.append({'name': name, 'version': version, 'source': kind, 'source_url': url,
                        'bins': (data or {}).get('bins') or []})

    return res


def read_installed() -> List[dict]:
    """ the crates installed with 'cargo install' (from cargo's own record of them) """
    try:
        with open(f'{get_home()}/.crates2.json') as f:
            return parse_crates2(f.read())
    except OSError:
        return []


def is_registry(crate: dict) -> bool:
    return crate.get('source') == 'registry' and 'crates.io-index' in (crate.get('source_url') or '')


def search(http: HttpClient, words: str, limit: int) -> List[dict]:
    res = http.get_json(f'{CRATES_API}/crates', params={'q': words, 'per_page': limit}, headers=HEADERS)
    return [c for c in (res or {}).get('crates') or () if not c.get('yanked')]


def most_downloaded(http: HttpClient, category: str = 'command-line-utilities', limit: int = 60) -> List[dict]:
    """ the crates of a crates.io category, the most downloaded first (libraries included) """
    res = http.get_json(f'{CRATES_API}/crates', params={'category': category, 'sort': 'downloads', 'per_page': limit},
                        headers=HEADERS)
    return [c for c in (res or {}).get('crates') or () if not c.get('yanked')]


def get_bin_names(http: HttpClient, name: str, version: str) -> Optional[List[str]]:
    """ the programs a crate version installs (empty for libraries). None when unknown """
    res = http.get_json(f'{CRATES_API}/crates/{name}/{version}', headers=HEADERS)

    if res and isinstance(res.get('version'), dict):
        return res['version'].get('bin_names') or []


def get_crates(http: HttpClient, names: Iterable[str]) -> Dict[str, dict]:
    """ crates.io data of several crates (one request every IDS_PER_REQUEST names) """
    names, res = list(names), {}

    for idx in range(0, len(names), IDS_PER_REQUEST):
        chunk = names[idx:idx + IDS_PER_REQUEST]
        data = http.get_json(f'{CRATES_API}/crates', params={'ids[]': chunk, 'per_page': len(chunk)},
                             headers=HEADERS)

        for crate in (data or {}).get('crates') or ():
            res[crate['name']] = crate

    return res


def get_latest_version(crate: dict) -> Optional[str]:
    return crate.get('max_stable_version') or crate.get('default_version') or crate.get('max_version')


def version_key(version: Optional[str]) -> Tuple:
    """ semver ordering ('1.2.3-beta' < '1.2.3') """
    if not version:
        return ()

    main, _, pre = version.partition('+')[0].partition('-')
    numbers = tuple(int(p) if p.isdigit() else 0 for p in main.split('.'))
    return numbers + ((1,) if not pre else (0, pre))


def is_newer(latest: Optional[str], current: Optional[str]) -> bool:
    return bool(latest and current) and version_key(latest) > version_key(current)


def _process(args: List[str]) -> SimpleProcess:
    return SimpleProcess([get_path(), *args], extra_paths={get_bin_dir()})


def install(name: str) -> SimpleProcess:
    """
    also upgrades an installed crate when a newer version exists.
    '--locked' builds with the dependency versions the authors tested (the crate's Cargo.lock): without it cargo
    picks the newest compatible ones, which can break the build (e.g. blue-build 0.9.42 with hybrid-array).
    """
    return _process(['install', '--locked', name])


def uninstall(name: str) -> SimpleProcess:
    return _process(['uninstall', name])
