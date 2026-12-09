import json
import os
import shutil
import subprocess
from typing import Set, List, Optional, Iterable

from bauh.commons.system import SimpleProcess, gen_env

KNOWN_PATHS = ('/home/linuxbrew/.linuxbrew/bin/brew', '/var/home/linuxbrew/.linuxbrew/bin/brew')
KINDS = ('formula',)  # casks are macOS applications: Homebrew on Linux does not install them


def get_path() -> Optional[str]:
    return shutil.which('brew') or next((p for p in KNOWN_PATHS if os.path.exists(p)), None)


def is_usable() -> bool:
    """brew refuses to work for a user who does not own its installation"""
    path = get_path()
    return bool(path) and os.stat(os.path.realpath(path)).st_uid == os.getuid()


def _run(args: List[str]) -> str:
    res = subprocess.run([get_path(), *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         stdin=subprocess.DEVNULL, env=gen_env())
    return res.stdout.decode(errors='replace')


def _read_json(args: List[str]) -> dict:
    try:
        return json.loads(_run(args)) or {}
    except json.JSONDecodeError:
        return {}


def read_installed() -> dict:
    return _read_json(['info', '--json=v2', '--installed'])


def available(kind: str = 'formula') -> Set[str]:
    """ the names Homebrew knows on this system ('brew info' fails for all of them if one is unknown) """
    return set(_run(['formulae' if kind == 'formula' else 'casks']).split())


def read_info(kind: str, names: Iterable[str]) -> dict:
    names = list(names)
    return _read_json(['info', '--json=v2', f'--{kind}', *names]) if names else {}


def search(kind: str, words: str) -> List[str]:
    return [line.strip() for line in _run(['search', f'--{kind}', *words.split()]).splitlines()
            if line.strip() and not line.startswith('==>')]


def _process(action: str, kind: str, names: Iterable[str]) -> SimpleProcess:
    return SimpleProcess([get_path(), action, f'--{kind}', *names])


def install(kind: str, name: str) -> SimpleProcess:
    return _process('install', kind, (name,))


def uninstall(kind: str, name: str) -> SimpleProcess:
    return _process('uninstall', kind, (name,))


def upgrade(kind: str, names: Iterable[str]) -> SimpleProcess:
    return _process('upgrade', kind, names)
