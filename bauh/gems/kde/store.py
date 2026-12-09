"""
KDE Store (OCS API) queries and the local KNewStuff registry: what Plasma's "Get New..." dialogs read and write
"""
import configparser
import glob
import os
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Set, Dict, List, Optional, Iterable

from bauh.api.http import HttpClient

PROVIDER = 'api.kde-look.org'
OCS_URL = f'https://{PROVIDER}/ocs/v1/content'
KNSRC_DIR = '/usr/share/knsrcfiles'
REGISTRY_DIR = f"{os.getenv('XDG_DATA_HOME', str(Path.home() / '.local/share'))}/knewstuff3"


def read_knsrc_categories(knsrc: str) -> List[str]:
    config = configparser.ConfigParser(interpolation=None, strict=False)

    try:
        config.read(f'{KNSRC_DIR}/{knsrc}.knsrc')
        value = config.get('KNewStuff', 'Categories', fallback='')
    except configparser.Error:
        return []

    return [c.strip() for c in value.split(',') if c.strip()]


class StoreClient:

    def __init__(self, http_client: HttpClient):
        self.http_client = http_client
        self._category_knsrc: Optional[Dict[str, str]] = None

    def get_category_knsrc(self, knsrc_files: Iterable[str]) -> Dict[str, str]:
        """
        :return: a dict mapping every store category id (subcategories included) to its knsrc file
        """
        if self._category_knsrc is None:
            res = self.http_client.get_json(f'{OCS_URL}/categories', params={'format': 'json'}) or {}
            categories = res.get('data') or []

            by_name = {}
            for cat in categories:
                for key in ('name', 'display_name'):
                    by_name.setdefault(str(cat.get(key)).lower(), str(cat['id']))

            mapping = {}
            for knsrc in knsrc_files:
                for name in read_knsrc_categories(knsrc):
                    cat_id = by_name.get(name.lower())

                    if cat_id:
                        mapping[cat_id] = knsrc

            # subcategories (e.g. 'Plasma 6 Clocks' inside 'Plasma 6 Extensions')
            changed = True
            while changed:
                changed = False
                for cat in categories:
                    cat_id, parent = str(cat['id']), str(cat.get('parent_id') or '')

                    if cat_id not in mapping and parent in mapping:
                        mapping[cat_id] = mapping[parent]
                        changed = True

            if mapping:
                self._category_knsrc = mapping
            else:
                return {}

        return self._category_knsrc

    def get_content(self, item_id: str) -> Optional[dict]:
        return get_content(self.http_client, item_id)

    def search(self, words: str, category_ids: Iterable[str], page_size: int) -> List[dict]:
        res = self.http_client.get_json(f'{OCS_URL}/data', params={'format': 'json', 'search': words,
                                                                     'categories': 'x'.join(category_ids),
                                                                     'pagesize': page_size,
                                                                     'sortmode': 'down'})
        return (res or {}).get('data') or []


def get_content(http_client: HttpClient, item_id: str) -> Optional[dict]:
    """ the KDE Store data of an item (OCS content) """
    res = http_client.get_json(f'{OCS_URL}/data/{item_id}', params={'format': 'json'}) or {}
    data = res.get('data') or []
    return data[0] if data else None


def get_downloads(content: dict) -> List[dict]:
    """ the files of an item: dicts with 'url', 'name', 'size' (KB) and 'version' """
    files, idx = [], 1

    while content.get(f'downloadlink{idx}') is not None or content.get(f'downloadname{idx}') is not None:
        url = content.get(f'downloadlink{idx}')

        if url:
            files.append({'url': url, 'name': content.get(f'downloadname{idx}') or url.split('/')[-1],
                          'size': content.get(f'downloadsize{idx}'),
                          'version': content.get(f'download_version{idx}') or content.get('version')})
        idx += 1

    return files


def read_registry(knsrc_files: Iterable[str], include_stale: bool = False) -> List[dict]:
    """
    :return: the entries installed through KNewStuff, each one as a dict of the registry fields plus 'knsrc'
    """
    entries = []
    for knsrc in knsrc_files:
        try:
            root = ET.parse(f'{REGISTRY_DIR}/{knsrc}.knsregistry').getroot()
        except (FileNotFoundError, ET.ParseError):
            continue

        for stuff in root.findall('stuff'):
            entry = {child.tag: (child.text or '').strip() for child in stuff}

            if entry.get('status') in ('installed', 'updateable') and entry.get('id'):
                entry['knsrc'] = knsrc
                entry['installedfiles'] = [e.text for e in stuff.findall('installedfile') if e.text]

                if include_stale or is_present(entry):
                    entries.append(entry)

    return entries


def is_present(entry: dict) -> bool:
    """
    False when none of the files KNewStuff recorded exists anymore: the item was removed without KNewStuff
    (e.g. an icon theme deleted from the system settings) and its registry entry was left behind
    """
    files = entry.get('installedfiles') or []

    if not files:
        return True

    for path in files:
        if path.endswith('/*'):  # a whole folder
            path = path[:-2]

        if glob.glob(path) if any(c in path for c in '*?[') else os.path.exists(path):
            return True

    return False


def stale_ids(knsrc_files: Iterable[str]) -> Set[str]:
    """ the ids of the registry entries whose files are gone """
    return {e['id'] for e in read_registry(knsrc_files, include_stale=True) if not is_present(e)}
