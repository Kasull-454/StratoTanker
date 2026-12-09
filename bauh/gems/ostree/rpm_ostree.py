import json
import os
import platform
import re
import shutil
import subprocess
from typing import Optional, List, Tuple, Dict, Iterable

from bauh.commons.system import SimpleProcess, gen_env

RE_SEARCH_LINE = re.compile(r'^(\S+)\s+:\s+(.*)$')
IGNORED_SEARCH_SUFFIXES = ('-debuginfo', '-debugsource')


def _run(cmd: List[str]) -> str:
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                         env=gen_env())
    return res.stdout.decode(errors='replace')


def is_available() -> bool:
    return bool(shutil.which('rpm-ostree')) and os.path.exists('/run/ostree-booted')


def read_status() -> Optional[dict]:
    try:
        return json.loads(_run(['rpm-ostree', 'status', '--json']))
    except json.JSONDecodeError:
        pass


def get_booted_and_pending(status: Optional[dict]) -> Tuple[Optional[dict], Optional[dict]]:
    """
    :return: the booted deployment and the one the next boot will use, if different (e.g: staged)
    """
    if not status or not status.get('deployments'):
        return None, None

    booted = next((d for d in status['deployments'] if d.get('booted')), None)
    first = status['deployments'][0]
    return booted, (first if first is not booted else None)


def get_layered(deployment: Optional[dict]) -> List[str]:
    if not deployment:
        return []

    return [*(deployment.get('requested-packages') or ()), *(deployment.get('requested-local-packages') or ())]


def query_rpms(names: Iterable[str]) -> Dict[str, Tuple[str, str, str]]:
    """
    :return: a dict mapping each installed name/NEVRA to (name, version-release, summary)
    """
    res = {}
    for name in names:
        fields = _run(['rpm', '-q', '--qf', '%{NAME}|%{VERSION}-%{RELEASE}|%{SUMMARY}', name]).split('|', 2)

        if len(fields) == 3:
            res[name] = (fields[0], fields[1], fields[2])

    return res


def query_info(name: str) -> Dict[str, str]:
    fields = ('name', 'version', 'release', 'arch', 'size', 'license', 'url', 'summary', 'description')
    qf = '\x1f'.join('%{' + f.upper() + '}' for f in fields)
    values = _run(['rpm', '-q', '--qf', qf, name]).split('\x1f')
    return dict(zip(fields, values)) if len(values) == len(fields) else {}


def search(words: str) -> List[Tuple[str, str]]:
    found, res = set(), []
    for line in _run(['rpm-ostree', 'search', *words.split()]).split('\n'):
        match = RE_SEARCH_LINE.match(line.strip())

        if match:
            name, summary = match.groups()

            if name not in found and not name.endswith(IGNORED_SEARCH_SUFFIXES):
                found.add(name)
                res.append((name, summary))

    return res


def install(name: str) -> SimpleProcess:
    return SimpleProcess(['rpm-ostree', 'install', '--idempotent', name])


def uninstall(name: str) -> SimpleProcess:
    return SimpleProcess(['rpm-ostree', 'uninstall', '--idempotent', name])


def format_size(size: int) -> str:
    for unit in ('B', 'kB', 'MB', 'GB'):
        if size < 1000 or unit == 'GB':
            return f'{size:.0f} {unit}' if unit == 'B' else f'{size:.1f} {unit}'

        size /= 1000


def parse_repoquery(output: str, arch: str) -> Optional[Dict[str, str]]:
    """ parses lines 'name|version-release|download size|arch', preferring the given arch over 'noarch' """
    found = {}

    for line in output.splitlines():
        fields = line.strip().split('|')

        if len(fields) == 4 and fields[3] in (arch, 'noarch'):
            found[fields[3]] = {'name': fields[0], 'version': fields[1],
                                'download_size': format_size(int(fields[2])) if fields[2].isdigit() else None}

    return found.get(arch) or found.get('noarch')


def query_repo(name: str) -> Optional[Dict[str, str]]:
    """
    looks for the package 'name' in the configured RPM repositories (the same rpm-ostree uses).
    Returns None if it is not available or if no 'dnf' is installed.
    """
    dnf = shutil.which('dnf5') or shutil.which('dnf')

    if not dnf:
        return None

    output = _run([dnf, 'repoquery', '-q', '--latest-limit=1', '--qf', '%{name}|%{version}-%{release}|%{downloadsize}|%{arch}\\n', name])
    return parse_repoquery(output, platform.machine())


def is_installed(name: str) -> bool:
    return subprocess.run(['rpm', '-q', '--quiet', name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          stdin=subprocess.DEVNULL).returncode == 0
