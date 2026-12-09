"""
Wraps 'plasmoid-updater' (https://github.com/uwuclxdy/plasmoid-updater), which checks and applies updates of the
Plasma components installed from the KDE Store
"""
import re
import shutil
import subprocess
from pathlib import Path
from typing import List, Optional, Dict

from bauh.commons.system import SimpleProcess, gen_env

RE_ANSI = re.compile(r'\x1b\[[0-9;]*[A-Za-z]')
RE_COLUMNS = re.compile(r'\s{2,}')
CHECK_COLUMNS = ('name', 'current', 'available', 'id', 'size', 'type')
UNKNOWN_VERSION = 'N/A'


def get_path() -> Optional[str]:
    path = shutil.which('plasmoid-updater')

    if not path:
        cargo_path = Path.home() / '.cargo/bin/plasmoid-updater'
        path = str(cargo_path) if cargo_path.exists() else None

    return path


def parse_table(output: str, columns: tuple) -> List[Dict[str, str]]:
    rows, header_found = [], False
    for line in RE_ANSI.sub('', output).splitlines():
        if not header_found:
            header_found = line.strip().startswith('NAME')
            continue

        values = RE_COLUMNS.split(line.strip())

        if len(values) == len(columns):
            row = dict(zip(columns, values))

            for key in ('current', 'available'):
                if row.get(key) == UNKNOWN_VERSION:
                    row[key] = None

            rows.append(row)

    return rows


def check() -> List[Dict[str, str]]:
    res = subprocess.run([get_path(), 'check'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         stdin=subprocess.DEVNULL, env=gen_env())
    return parse_table(res.stdout.decode(errors='replace'), CHECK_COLUMNS)


def update(name: str) -> SimpleProcess:
    return SimpleProcess([get_path(), 'update', '--yes', '--no-restart-plasma', name])
