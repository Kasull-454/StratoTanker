"""
What StratoTanker shows besides the installed packages: the categories (Flathub's, plus a 'CLI' one with command line
tools from Homebrew) and the bundles (data/bundles.yml).
"""
import os
import platform
import traceback
from concurrent.futures import ThreadPoolExecutor
from typing import List, Optional, Iterable, Dict

import yaml

from bauh.api.abstract.model import SoftwarePackage

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
FLATHUB_CATEGORY_URL = 'https://flathub.org/api/v2/collection/category/{}?page=1&per_page={}'
FLATHUB_COLLECTION_URL = 'https://flathub.org/api/v2/collection/{}?page=1&per_page={}'

# the lists of the Home (Flathub's collections)
HOME_LISTS = (
    {'key': 'recently-added', 'label': 'Novità'},
    {'key': 'recently-updated', 'label': 'Aggiornate da poco'},
    {'key': 'trending', 'label': 'In tendenza'},
    {'key': 'popular', 'label': 'Popolari'},
)
FLATHUB_ICON_URL = 'https://dl.flathub.org/repo/appstream/x86_64/icons/128x128/{}.png'
CLI = 'CLI'

# Flathub's main categories (as in its own store), with the 'CLI' section at the end
CATEGORIES = (
    {'key': 'AudioVideo', 'label': 'Multimedia', 'desc': 'Audio, video, musica e streaming', 'icon': 'applications-multimedia'},
    {'key': 'Game', 'label': 'Gaming', 'desc': 'Giochi, launcher ed emulatori', 'icon': 'applications-games'},
    {'key': 'Office', 'label': 'Ufficio', 'desc': 'Documenti, fogli di calcolo, note e PDF', 'icon': 'applications-office'},
    {'key': 'Graphics', 'label': 'Grafica', 'desc': 'Disegno, foto, 3D e design', 'icon': 'applications-graphics'},
    {'key': 'Network', 'label': 'Internet', 'desc': 'Browser, posta, chat e download', 'icon': 'applications-internet'},
    {'key': 'Development', 'label': 'Sviluppo', 'desc': 'Editor, IDE e strumenti per programmare', 'icon': 'applications-development'},
    {'key': 'Education', 'label': 'Istruzione', 'desc': 'Imparare, studiare, insegnare', 'icon': 'applications-education'},
    {'key': 'Science', 'label': 'Scienza', 'desc': 'Matematica, astronomia, dati', 'icon': 'applications-science'},
    {'key': 'System', 'label': 'Sistema', 'desc': 'Monitor, dischi, impostazioni', 'icon': 'applications-system'},
    {'key': 'Utility', 'label': 'Accessori', 'desc': 'Piccoli strumenti di tutti i giorni', 'icon': 'applications-utilities'},
    {'key': CLI, 'label': 'CLI', 'desc': 'I più scaricati da Homebrew e Cargo', 'icon': 'utilities-terminal'},
)

def read_bundles(path: Optional[str] = None) -> List[dict]:
    """ [{key, name, desc, kind, icon, status, items: [{gem, id, name, note}]}] """
    try:
        with open(path or os.path.join(DATA_DIR, 'bundles.yml'), encoding='utf-8') as f:
            data = yaml.safe_load(f) or {}
    except (OSError, yaml.YAMLError):
        traceback.print_exc()
        return []

    bundles = []

    for key, bundle in (data.get('bundles') or {}).items():
        if not isinstance(bundle, dict):
            continue

        items = [i for i in bundle.get('items') or () if isinstance(i, dict) and i.get('id')]
        bundles.append({'key': key, 'name': bundle.get('name') or key, 'desc': bundle.get('description') or '',
                        'kind': bundle.get('kind') or 'set', 'icon': bundle.get('icon') or 'package-x-generic',
                        'status': bundle.get('status') or '',
                        'items': [{'gem': i.get('gem') or 'flatpak', 'id': str(i['id']),
                                   'name': i.get('name') or str(i['id']).split('.')[-1], 'note': i.get('note') or '',
                                   'icon': item_icon(i)} for i in items]})

    return bundles


def item_icon(item: dict) -> str:
    """ an icon for a bundle item: Flathub's icon of the app, a theme name otherwise """
    if item.get('icon'):
        return item['icon']

    if (item.get('gem') or 'flatpak') == 'flatpak':
        return FLATHUB_ICON_URL.format(item['id'])

    return {'brew': 'utilities-terminal', 'cargo': 'utilities-terminal', 'scramjet': 'preferences-desktop-theme'}.get(
        item.get('gem'), 'package-x-generic')


def flathub_category(http_client, category: str, installed_ids: Iterable[str], i18n, limit: int = 60) -> List[SoftwarePackage]:
    """ the apps of a Flathub category as bauh Flatpak packages (installable from 'flathub') """
    return flathub_apps(http_client, FLATHUB_CATEGORY_URL.format(category, limit), installed_ids, i18n)


def flathub_collection(http_client, collection: str, installed_ids: Iterable[str], i18n, limit: int = 60) -> List[SoftwarePackage]:
    """ a Flathub collection: 'recently-added', 'recently-updated', 'trending', 'popular' """
    return flathub_apps(http_client, FLATHUB_COLLECTION_URL.format(collection, limit), installed_ids, i18n)


def flathub_apps(http_client, url: str, installed_ids: Iterable[str], i18n) -> List[SoftwarePackage]:
    from bauh.gems.flatpak.model import FlatpakApplication

    res = http_client.get_json(url) or {}
    installed_ids = set(installed_ids)
    arch = platform.machine()
    pkgs = []

    for hit in res.get('hits') or ():
        app_id = hit.get('app_id')

        if not app_id or hit.get('type') not in (None, 'desktop-application', 'console-application'):
            continue

        pkg = FlatpakApplication(id=app_id, name=hit.get('name') or app_id, description=hit.get('summary'),
                                 origin='flathub', branch='stable', arch=arch, ref=f'app/{app_id}/{arch}/stable',
                                 i18n=i18n, installed=app_id in installed_ids)
        pkg.icon_url = hit.get('icon')
        pkgs.append(pkg)

    return pkgs


def cli_popular(managers: Iterable, limit: int = 25) -> List[SoftwarePackage]:
    """ the most downloaded command line tools of Homebrew and Cargo (up to 'limit' each), alternated """
    lists = []

    with ThreadPoolExecutor(max_workers=2) as executor:
        for future in [executor.submit(m.popular, limit) for m in managers if hasattr(m, 'popular')]:
            try:
                lists.append(future.result())
            except Exception:
                traceback.print_exc()

    mixed = []
    for idx in range(max((len(pkgs) for pkgs in lists), default=0)):
        mixed.extend(pkgs[idx] for pkgs in lists if idx < len(pkgs))

    return mixed


def categories() -> List[Dict[str, str]]:
    return [dict(c) for c in CATEGORIES]


def home_lists() -> List[Dict[str, str]]:
    return [dict(h) for h in HOME_LISTS]


def bundle_package(item: dict, managers: list, i18n) -> Optional[tuple]:
    """ (manager, package) for a bundle item: built from its id, as the lists of the gems build them """
    if not managers:
        return None

    man, gem, item_id = managers[0], item['gem'], item['id']

    if gem == 'flatpak':
        from bauh.gems.flatpak.model import FlatpakApplication
        arch = platform.machine()
        pkg = FlatpakApplication(id=item_id, name=item.get('name') or item_id, origin='flathub', branch='stable',
                                 arch=arch, ref=f'app/{item_id}/{arch}/stable', i18n=i18n)
        pkg.icon_url = item.get('icon')
    elif gem == 'brew':
        from bauh.gems.brew.model import BrewPackage
        pkg = BrewPackage(name=item_id, kind='formula')
    elif gem == 'cargo':
        from bauh.gems.cargo.model import CargoPackage
        pkg = CargoPackage(name=item_id)
    elif gem == 'scramjet':
        from bauh.gems.scramjet.model import ScramjetPackage
        pkg = ScramjetPackage(name=item_id)
    else:
        try:
            res = man.search(words=item_id, disk_loader=None, limit=-1, is_url=False)
            pkg = next((p for p in (*(res.installed or ()), *(res.new or ())) if p.id == item_id or p.name == item_id), None)
        except Exception:
            traceback.print_exc()
            pkg = None

    return (man, pkg) if pkg else None
