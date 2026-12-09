"""
Installs and removes KDE Store content the way KNewStuff does, without its dialog:
- KPackages (widgets, Plasma styles, global themes, KWin scripts / effects, wallpaper plugins, Aurorae decorations)
  with 'kpackagetool6'
- archives (color schemes, icon and cursor themes) extracted to their folder
and records them in the KNewStuff registry, which Plasma, 'plasmoid-updater' and bauh read.
"""
import json
import os
import shutil
import tarfile
import xml.etree.ElementTree as ET
import zipfile
from datetime import date
from pathlib import Path
from typing import Optional, List, Tuple, Dict

from bauh.commons.system import SimpleProcess
from bauh.gems.kde import store

DATA_DIR = os.getenv('XDG_DATA_HOME') or str(Path.home() / '.local/share')

# knsrc -> (kpackage type, folder of the packages inside the data dir)
KPACKAGES: Dict[str, Tuple[str, str]] = {
    'plasmoids': ('Plasma/Applet', 'plasma/plasmoids'),
    'plasma-themes': ('Plasma/Theme', 'plasma/desktoptheme'),
    'lookandfeel': ('Plasma/LookAndFeel', 'plasma/look-and-feel'),
    'kwinscripts': ('KWin/Script', 'kwin/scripts'),
    'kwineffect': ('KWin/Effect', 'kwin/effects'),
    'wallpaperplugin': ('Plasma/Wallpaper', 'plasma/wallpapers'),
    'aurorae': ('KWin/Aurorae', 'aurorae/themes'),
}

# knsrc -> folder the archive is extracted to (as in their .knsrc files)
ARCHIVES: Dict[str, str] = {
    'colorschemes': f'{DATA_DIR}/color-schemes',
    'icons': f'{DATA_DIR}/icons',
    'xcursor': str(Path.home() / '.icons'),
}


def is_supported(knsrc: Optional[str]) -> bool:
    return knsrc in KPACKAGES or knsrc in ARCHIVES


# ---------------------------------------------------------------------- KPackages
def _read_member(path: str, member_suffix: str) -> Optional[bytes]:
    """ the shallowest file of an archive whose name ends with 'member_suffix' """
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as zf:
            names = sorted((n for n in zf.namelist() if n.endswith(member_suffix)), key=lambda n: n.count('/'))
            return zf.read(names[0]) if names else None

    if tarfile.is_tarfile(path):
        with tarfile.open(path) as tf:
            members = sorted((m for m in tf.getmembers() if m.isfile() and m.name.endswith(member_suffix)),
                             key=lambda m: m.name.count('/'))
            if members:
                f = tf.extractfile(members[0])
                return f.read() if f else None


def package_id(path: str) -> Optional[str]:
    """ the plugin id of a KPackage archive (KPlugin.Id in metadata.json, or the old metadata.desktop) """
    raw = _read_member(path, 'metadata.json')

    if raw:
        try:
            plugin_id = (json.loads(raw.decode('utf-8', errors='replace')).get('KPlugin') or {}).get('Id')

            if plugin_id:
                return plugin_id
        except ValueError:
            pass

    raw = _read_member(path, 'metadata.desktop')

    if raw:
        for line in raw.decode('utf-8', errors='replace').splitlines():
            if line.startswith('X-KDE-PluginInfo-Name='):
                return line.split('=', 1)[1].strip() or None


def package_dir(knsrc: str, plugin_id: str) -> str:
    return f'{DATA_DIR}/{KPACKAGES[knsrc][1]}/{plugin_id}'


def kpackage_install(knsrc: str, path: str, upgrade: bool) -> SimpleProcess:
    return SimpleProcess(['kpackagetool6', '-t', KPACKAGES[knsrc][0], '-u' if upgrade else '-i', path])


def kpackage_remove(knsrc: str, plugin_id: str) -> SimpleProcess:
    return SimpleProcess(['kpackagetool6', '-t', KPACKAGES[knsrc][0], '-r', plugin_id])


def plugin_id_from_files(knsrc: str, installed_files: List[str]) -> Optional[str]:
    """ e.g. '.../plasma/plasmoids/com.github.x.kdoit/metadata.json' -> 'com.github.x.kdoit' """
    root = f'{DATA_DIR}/{KPACKAGES[knsrc][1]}/'

    for path in installed_files:
        if path.startswith(root):
            plugin_id = path[len(root):].split('/')[0]

            if plugin_id and plugin_id != '*':
                return plugin_id


# ---------------------------------------------------------------------- archives
def _safe_target(dest: str, name: str) -> Optional[str]:
    target = os.path.realpath(os.path.join(dest, name))
    return target if target == os.path.realpath(dest) or target.startswith(os.path.realpath(dest) + os.sep) else None


def extract(path: str, dest: str) -> List[str]:
    """
    extracts an archive (or copies a plain file, e.g. a .colors) to 'dest'.
    :return: the installed entries the KNewStuff way: files and 'folder/*' for folders
    """
    os.makedirs(dest, exist_ok=True)
    tops = set()

    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as zf:
            for name in zf.namelist():
                if _safe_target(dest, name):
                    tops.add(name.split('/')[0])
                    zf.extract(name, dest)
    elif tarfile.is_tarfile(path):
        with tarfile.open(path) as tf:
            members = [m for m in tf.getmembers() if _safe_target(dest, m.name)]

            for m in members:
                tops.add(m.name.lstrip('./').split('/')[0])

            tf.extractall(dest, members=members, filter='data')  # 'data': no absolute paths, devices, unsafe links
    else:
        shutil.copy2(path, dest)
        tops.add(os.path.basename(path))

    entries = []
    for top in sorted(t for t in tops if t):
        full = os.path.join(dest, top)
        entries.append(f'{full}/*' if os.path.isdir(full) else full)

    return entries


def remove_files(installed_files: List[str]) -> List[str]:
    """ removes what an archive installed (only inside the user's home). :return: the paths that failed """
    home, failed = str(Path.home()), []

    for path in installed_files:
        target = path[:-2] if path.endswith('/*') else path

        if not os.path.realpath(target).startswith(home + os.sep):
            failed.append(path)
            continue

        try:
            if os.path.isdir(target) and not os.path.islink(target):
                shutil.rmtree(target)
            elif os.path.lexists(target):
                os.remove(target)
        except OSError:
            failed.append(path)

    return failed


# ---------------------------------------------------------------------- KNewStuff registry
def _registry_file(knsrc: str) -> str:
    return f'{store.REGISTRY_DIR}/{knsrc}.knsregistry'


def _load_registry(knsrc: str) -> ET.ElementTree:
    try:
        return ET.parse(_registry_file(knsrc))
    except (FileNotFoundError, ET.ParseError):
        return ET.ElementTree(ET.Element('hotnewstuffregistry'))


def registry_add(knsrc: str, data: dict, installed_files: List[str]):
    """ records an installed item like KNewStuff does ('data' is the KDE Store OCS content) """
    tree = _load_registry(knsrc)
    root = tree.getroot()
    item_id = str(data.get('id'))

    for old in [s for s in root.findall('stuff') if (s.findtext('id') or '').strip() == item_id]:
        root.remove(old)

    stuff = ET.SubElement(root, 'stuff', {'category': str(data.get('typeid') or '')})
    fields = (('name', data.get('name')), ('providerid', store.PROVIDER), ('author', data.get('personid')),
              ('homepage', data.get('detailpage')), ('licence', data.get('license') or ''),
              ('version', data.get('version') or ''), ('id', item_id),
              ('releasedate', str(data.get('changed') or data.get('created') or date.today().isoformat())[:10]),
              ('summary', data.get('summary') or data.get('description') or ''),
              ('preview', data.get('previewpic1') or data.get('smallpreviewpic1') or ''))

    for tag, value in fields:
        ET.SubElement(stuff, tag).text = '' if value is None else str(value)

    for path in installed_files:
        ET.SubElement(stuff, 'installedfile').text = path

    ET.SubElement(stuff, 'status').text = 'installed'
    os.makedirs(store.REGISTRY_DIR, exist_ok=True)
    tree.write(_registry_file(knsrc), encoding='UTF-8', xml_declaration=True)


def registry_remove(knsrc: str, item_id: str):
    tree = _load_registry(knsrc)
    root = tree.getroot()
    removed = [s for s in root.findall('stuff') if (s.findtext('id') or '').strip() == str(item_id)]

    for stuff in removed:
        root.remove(stuff)

    if removed:
        tree.write(_registry_file(knsrc), encoding='UTF-8', xml_declaration=True)
