"""
'scramjet' (packages built from source for image based systems): its command line and data. The Go version reads
declarative '.sjpkg' packages (YAML); the former bash script read '.scram' recipes (shell scripts): both share the same
database, so the packages installed by either are read here.

The installed packages are read from scramjet's own database (<data>/db/<pkg>/meta, 'key=value' lines) instead of
its colored output. A package needs an upgrade (a rebuild) when the libraries it was built against (its 'abi:'
entries) changed on the host, or when its sources have new upstream commits: the same rules as 'scramjet upgrade'.
"""
import os
import re
import shutil
import subprocess
from typing import Dict, List, Optional, Tuple, Iterable

import yaml

from bauh.commons.system import SimpleProcess, gen_env

RE_SEARCH_LINE = re.compile(r'^(\S+)\s+(.*)$')
RE_INFO_LINE = re.compile(r'^([^:]+):\s*(.*)$')
RE_RECIPE_VAR = re.compile(r'^\s*(pkgdesc|pkgver|url|source_git|kind)=(["\']?)(.*?)\2\s*(#.*)?$')
RE_CONFIG_VAR = re.compile(r'^\s*([A-Z_]+)=(["\']?)(.*?)\2\s*$')
RE_ANSI = re.compile(r'\x1b\[[0-9;]*[A-Za-z]')

# 'scramjet info' labels -> info keys
INFO_FIELDS = {'Nome': 'name', 'Descrizione': 'description', 'Sorgenti': 'sources', 'Ricetta': 'recipe',
               'Pacchetto': 'recipe', 'Tipo': 'kind', 'Varianti': 'variants', 'Dip. box': 'box_deps',
               'Dip. host': 'host_deps', 'Controllo': 'abi_check', 'Nota': 'note', 'Installato': 'installed'}
RECIPE_EXTENSIONS = ('.sjpkg', '.scram')

# package kinds installed by their own steps (not built by scramjet): no rpm-ostree layer ('--system')
SELF_INSTALLED_KINDS = ('script', 'project', 'prebuilt')

# exit codes of 'scramjet install'
EXIT_ALIGNMENT = 3  # host and build container are not aligned
EXIT_HOST_DEPS = 5  # system packages to layer first (a reboot is needed)


def get_path() -> Optional[str]:
    path = shutil.which('scramjet')

    if not path:
        local = os.path.expanduser('~/.local/bin/scramjet')
        path = local if os.path.isfile(local) else None

    return path


def get_data_dir() -> str:
    return f"{os.getenv('XDG_DATA_HOME') or os.path.expanduser('~/.local/share')}/scramjet"


def get_config_file() -> str:
    return f"{os.getenv('XDG_CONFIG_HOME') or os.path.expanduser('~/.config')}/scramjet/config"


def read_config(path: Optional[str] = None) -> Dict[str, str]:
    """ the simple 'VAR=value' assignments of scramjet's config (a shell script) """
    res = {}

    try:
        with open(path or get_config_file()) as f:
            for line in f:
                match = RE_CONFIG_VAR.match(line)

                if match:
                    res[match.group(1)] = match.group(3)
    except OSError:
        pass

    return res


def parse_meta(content: str) -> dict:
    meta, abi = {}, {}

    for line in content.splitlines():
        key, sep, value = line.partition('=')

        if sep:
            if key.startswith('abi:'):
                abi[key[4:]] = value
            else:
                meta[key] = value

    meta['abi'] = abi
    return meta


def read_installed(data_dir: Optional[str] = None) -> Dict[str, dict]:
    db = f'{data_dir or get_data_dir()}/db'
    res = {}

    try:
        names = sorted(os.listdir(db))
    except OSError:
        return res

    for name in names:
        try:
            with open(f'{db}/{name}/meta') as f:
                res[name] = parse_meta(f.read())
        except OSError:
            continue

    return res


def recipe_base(path: str) -> str:
    """ the package name of a recipe file ('/x/better-blur-dx.scram' -> 'better-blur-dx') """
    name = os.path.basename(path)

    for ext in RECIPE_EXTENSIONS:
        if name.endswith(ext):
            return name[:-len(ext)]

    return name


def read_sjpkg_vars(path: str) -> Dict[str, str]:
    """ the same few fields of a '.sjpkg' package, with the names of the '.scram' recipes """
    try:
        with open(path) as f:
            data = yaml.safe_load(f)
    except (OSError, yaml.YAMLError):
        return {}

    if not isinstance(data, dict):
        return {}

    source = data.get('source') if isinstance(data.get('source'), dict) else {}
    fields = {'pkgdesc': data.get('description'), 'url': data.get('url'), 'source_git': source.get('git'),
              'kind': data.get('kind') or 'build'}
    return {k: str(v).strip() for k, v in fields.items() if v}


def read_recipe_vars(path: Optional[str]) -> Dict[str, str]:
    """ a few fields of a package: read from a '.sjpkg', or plain assignments of a '.scram' (never run) """
    if path and path.endswith('.sjpkg'):
        return read_sjpkg_vars(path)

    res = {}

    if path:
        try:
            with open(path) as f:
                for line in f:
                    match = RE_RECIPE_VAR.match(line)

                    if match and match.group(1) not in res:
                        res[match.group(1)] = match.group(3).replace('\\"', '"')  # pkgdesc="a \"b\""
        except OSError:
            pass

    return res


def parse_search(output: str) -> List[Tuple[str, str]]:
    res = []

    for line in RE_ANSI.sub('', output).splitlines():
        match = RE_SEARCH_LINE.match(line.strip())

        if match:
            res.append((match.group(1), match.group(2).strip()))

    return res


def parse_info(output: str) -> Dict[str, str]:
    res = {}

    for line in RE_ANSI.sub('', output).splitlines():
        match = RE_INFO_LINE.match(line)

        if match and match.group(1).strip() in INFO_FIELDS:
            res[INFO_FIELDS[match.group(1).strip()]] = match.group(2).strip()

    return res


def _run(args: List[str], timeout: int = 60) -> str:
    try:
        res = subprocess.run([get_path(), *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             stdin=subprocess.DEVNULL, env=gen_env(), timeout=timeout)
    except subprocess.TimeoutExpired:
        return ''

    return res.stdout.decode(errors='replace')


def search(words: str) -> List[Tuple[str, str]]:
    """ (name, description) of the recipes matching 'words' (all of them when empty) """
    return parse_search(_run(['search', words.strip()]))


def info(name: str) -> Dict[str, str]:
    return parse_info(_run(['info', name]))


def abi_key(version: str, level: str) -> str:
    """ the part of a 'version-release' that must match (same rules as scramjet's ABI_LEVEL) """
    if level == 'release':
        return version

    ver = version.rsplit('-', 1)[0]

    if level == 'version':
        return ver

    parts = ver.split('.')
    return '.'.join(parts[:2])


def host_versions(names: Iterable[str]) -> Dict[str, str]:
    names = list(names)

    if not names:
        return {}

    res = subprocess.run(['rpm', '-q', '--qf', '%{NAME} %{VERSION}-%{RELEASE}\\n', *names], stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    versions = {}

    for line in res.stdout.decode(errors='replace').splitlines():
        fields = line.split()

        if len(fields) == 2 and fields[0] not in versions:
            versions[fields[0]] = fields[1]

    return versions


def abi_changes(meta: dict, current: Dict[str, str], level: str) -> List[Tuple[str, str, str]]:
    """ (package, built against, installed now) for the libraries that changed since the package was built """
    res = []

    for pkg, built in (meta.get('abi') or {}).items():
        now = current.get(pkg)

        if built and now and abi_key(built, level) != abi_key(now, level):
            res.append((pkg, built, now))

    return res


def upstream_commits(name: str, data_dir: Optional[str] = None, fetch: bool = True) -> int:
    """ the commits of the tracked upstream branch that the built sources do not have yet """
    src = f'{data_dir or get_data_dir()}/src/{name}'

    if not os.path.isdir(f'{src}/.git'):
        return 0

    try:
        if fetch:
            subprocess.run(['git', '-C', src, 'fetch', '--quiet', 'origin'], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, timeout=30)

        res = subprocess.run(['git', '-C', src, 'rev-list', '--count', 'HEAD..@{u}'], stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, timeout=10)
        out = res.stdout.decode().strip()
        return int(out) if res.returncode == 0 and out.isdigit() else 0
    except (subprocess.TimeoutExpired, OSError):
        return 0


def _process(args: List[str], extra_env: Optional[dict] = None) -> SimpleProcess:
    """
    'setsid' detaches scramjet from any terminal: its questions get 'no' and 'sudo' asks through SUDO_ASKPASS.
    'sed' drops the colors of its output (pipefail keeps scramjet's exit code).
    """
    script = 'set -o pipefail; "$0" "$@" 2>&1 | sed -u "s/\\x1b\\[[0-9;]*[A-Za-z]//g"'
    return SimpleProcess(['setsid', '-w', 'bash', '-c', script, get_path(), *args], extra_env=extra_env)


def install(name: str, system: bool = False, extra_env: Optional[dict] = None,
            variant: Optional[str] = None) -> SimpleProcess:
    return _process(['install', *(['--system'] if system else []), *(['--variant', variant] if variant else []), name],
                    extra_env)


def parse_variants(value: Optional[str]) -> List[str]:
    """ 'default, x11' ('Varianti' of 'scramjet info') """
    return [v.strip() for v in (value or '').split(',') if v.strip()]


def upgrade(name: str, extra_env: Optional[dict] = None) -> SimpleProcess:
    return _process(['upgrade', name], extra_env)


def remove(name: str, extra_env: Optional[dict] = None) -> SimpleProcess:
    return _process(['remove', name], extra_env)


def update_recipes() -> SimpleProcess:
    return _process(['update'])


def check_alignment() -> SimpleProcess:
    return _process(['check'])
