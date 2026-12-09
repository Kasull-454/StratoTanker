"""
Checks, without changing anything, if 'ujust update' has a new system image to deploy.
Its Flatpak and Homebrew updates are shown by the 'flatpak' and 'brew' gems.
"""
import json
import re
import shutil
import subprocess
from typing import List, Optional, Tuple

from bauh.commons.system import gen_env

RE_CHECK_FIELD = re.compile(r'^\s*(Version|Digest|Commit):\s*(\S+)', re.MULTILINE)


class PendingUpdate:

    def __init__(self, component: str, id_: str, name: str, version: Optional[str], latest_version: Optional[str],
                 description: Optional[str] = None):
        """
        :param component: what will be updated (currently only 'system')
        """
        self.component = component
        self.id = id_
        self.name = name
        self.version = version
        self.latest_version = latest_version
        self.description = description


def _run(cmd: List[str], extra_env: Optional[dict] = None) -> Tuple[int, str]:
    env = gen_env()

    if extra_env:
        env.update(extra_env)

    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, env=env)
    return res.returncode, res.stdout.decode(errors='replace')


def is_ujust_available() -> bool:
    if not shutil.which('ujust'):
        return False

    return 'update' in _run(['ujust', '--summary'])[1].split()


def read_system_status() -> Tuple[Optional[str], Optional[str]]:
    """
    :return: the booted image version and the version staged for the next boot (if any)
    """
    try:
        status = json.loads(_run(['rpm-ostree', 'status', '--json'])[1])
    except json.JSONDecodeError:
        return None, None

    deployments = status.get('deployments') or []
    booted = next((d for d in deployments if d.get('booted')), None)
    staged = next((d for d in deployments if d.get('staged')), None)
    return (booted or {}).get('version'), (staged or {}).get('version') if staged else None


def check_system() -> List[PendingUpdate]:
    if not shutil.which('rpm-ostree'):
        return []

    booted_version, staged_version = read_system_status()
    output = _run(['rpm-ostree', 'upgrade', '--check'])[1]

    if 'AvailableUpdate' not in output:
        return []

    fields = dict(RE_CHECK_FIELD.findall(output.split('AvailableUpdate', 1)[1]))
    latest = fields.get('Version') or (fields.get('Digest') or fields.get('Commit') or '')[:19] or None
    return [PendingUpdate('system', 'system-image', 'system image', staged_version or booted_version, latest)]
