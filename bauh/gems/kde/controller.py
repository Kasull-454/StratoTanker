import html
import os
import shutil
import tempfile
from typing import List, Set, Type, Optional, Tuple, Generator, Dict

from bauh.api.abstract.controller import SoftwareManager, SearchResult, ApplicationContext, UpgradeRequirements, \
    TransactionResult, SoftwareAction
from bauh.api.abstract.disk import DiskCacheLoader
from bauh.api.abstract.handler import ProcessWatcher, TaskManager
from bauh.api.abstract.model import SoftwarePackage, PackageHistory, PackageUpdate
from bauh.api.abstract.view import MessageType, InputOption, SingleSelectComponent, SelectViewType
from bauh.commons.html import bold, strip_html
from bauh.commons.system import ProcessHandler, SimpleProcess
from bauh.gems.kde import KNSRC_FILES, store, updater, installer
from bauh.gems.kde.model import KdeStoreItem

DESCRIPTION_MAX = 160


def clean_summary(summary: Optional[str]) -> Optional[str]:
    if not summary:
        return None

    text = ' '.join(html.unescape(strip_html(summary.replace('<br', ' <br'))).split())
    return text if len(text) <= DESCRIPTION_MAX else text[:DESCRIPTION_MAX - 1] + '…'


class KdeStoreManager(SoftwareManager):
    """
    Plasma widgets, themes and other KDE Store content ('Get New...' / KNewStuff).
    Installed and removed with kpackagetool6 (or extracted, for archives) and recorded in the KNewStuff registry,
    like Plasma's 'Get New...' does; updated through 'plasmoid-updater'.
    """

    def __init__(self, context: ApplicationContext):
        super(KdeStoreManager, self).__init__(context=context)
        self.i18n = context.i18n
        self.logger = context.logger
        self.enabled = True
        self.client = store.StoreClient(context.http_client)

    def _map_registry_entry(self, entry: dict) -> KdeStoreItem:
        return KdeStoreItem(id=entry['id'], name=entry.get('name') or entry['id'], knsrc=entry['knsrc'],
                            version=entry.get('version') or None, description=clean_summary(entry.get('summary')),
                            installed=True, icon_url=entry.get('preview') or None, author=entry.get('author'),
                            homepage=entry.get('homepage'), license=entry.get('licence') or None,
                            category=self._knsrc_label(entry['knsrc']))

    def _knsrc_label(self, knsrc: Optional[str]) -> Optional[str]:
        return self.i18n.get(f'gem.kde.type.kde_{knsrc}.label') if knsrc else None

    def search(self, words: str, disk_loader: Optional[DiskCacheLoader], limit: int = -1, is_url: bool = False) -> SearchResult:
        if is_url or not words.strip():
            return SearchResult.empty()

        category_knsrc = self.client.get_category_knsrc(KNSRC_FILES)

        if not category_knsrc:
            self.logger.warning('Could not read the KDE Store categories')
            return SearchResult.empty()

        installed = {e['id']: e for e in store.read_registry(KNSRC_FILES)}
        res = SearchResult([], [], 0)

        for data in self.client.search(words, category_knsrc.keys(), limit if limit > 0 else 50):
            item_id = str(data['id'])

            if item_id in installed:
                res.installed.append(self._map_registry_entry(installed[item_id]))
                continue

            res.new.append(KdeStoreItem(id=item_id, name=data.get('name'),
                                        knsrc=category_knsrc.get(str(data.get('typeid'))),
                                        latest_version=data.get('version') or None,
                                        description=clean_summary(data.get('summary') or data.get('description')),
                                        icon_url=data.get('previewpic1') or data.get('smallpreviewpic1') or None,
                                        author=data.get('personid'), homepage=data.get('detailpage'),
                                        category=self._knsrc_label(category_knsrc.get(str(data.get('typeid'))))
                                        or data.get('typename')))

        res.update_total()
        return res

    def _check_updates(self) -> List[Dict[str, str]]:
        if not updater.get_path():
            return []

        try:
            stale = store.stale_ids(KNSRC_FILES)  # removed items 'plasmoid-updater' still lists (it cannot update them)
            return [row for row in updater.check() if row['id'] not in stale]
        except Exception:
            self.logger.exception("Could not check updates with 'plasmoid-updater'")
            return []

    def read_installed(self, disk_loader: Optional[DiskCacheLoader], limit: int = -1, only_apps: bool = False,
                       pkg_types: Optional[Set[Type[SoftwarePackage]]] = None, internet_available: bool = None) -> SearchResult:
        items = {e['id']: self._map_registry_entry(e) for e in store.read_registry(KNSRC_FILES)}

        if internet_available is not False:
            for row in self._check_updates():
                item = items.get(row['id'])

                if not item:  # installed outside KNewStuff, but 'plasmoid-updater' still knows it
                    item = KdeStoreItem(id=row['id'], name=row['name'], knsrc=None, version=row['current'],
                                        installed=True, category=row['type'])
                    items[row['id']] = item

                item.update = True
                item.latest_version = row['available'] or self.i18n['kde.version.unknown']
                item.updater_name = row['name']  # plasmoid-updater knows it by its own name (not the store one)

        pkgs = list(items.values())
        return SearchResult(pkgs, None, len(pkgs))

    def downgrade(self, pkg: KdeStoreItem, root_password: Optional[str], watcher: ProcessWatcher) -> bool:
        return False

    def _restart_plasma_if_confirmed(self, watcher: ProcessWatcher):
        if watcher.request_confirmation(title=self.i18n['kde.restart_plasma.title'],
                                        body=self.i18n['kde.restart_plasma.body'],
                                        confirmation_label=self.i18n['yes'].capitalize(),
                                        deny_label=self.i18n['bt.not_now']):
            ProcessHandler(watcher).handle_simple(SimpleProcess(['systemctl', '--user', 'restart',
                                                                 'plasma-plasmashell.service']))

    def _updater_name(self, pkg: KdeStoreItem) -> str:
        """
        the name 'plasmoid-updater update' accepts (e.g. 'KDoit' for the store item 'KDoit - To Do Widget'):
        both share the KDE Store id
        """
        if pkg.updater_name:
            return pkg.updater_name

        row = next((r for r in self._check_updates() if r['id'] == pkg.id), None)
        return row['name'] if row else pkg.name

    def upgrade(self, requirements: UpgradeRequirements, root_password: Optional[str], watcher: ProcessWatcher) -> bool:
        handler = ProcessHandler(watcher)
        pkgs = [r.pkg for r in requirements.to_upgrade or ()]

        for pkg in pkgs:
            watcher.change_substatus(self.i18n['kde.upgrade.substatus'].format(bold(pkg.name)))

            if not handler.handle_simple(updater.update(self._updater_name(pkg)))[0]:
                return False

        if pkgs:
            self._restart_plasma_if_confirmed(watcher)

        return True

    def _download(self, pkg: KdeStoreItem, content: dict, watcher: ProcessWatcher) -> Optional[str]:
        """ downloads the item file (the user chooses when the item has more than one) """
        files = store.get_downloads(content)

        if not files:
            watcher.show_message(title=self.i18n['error'].capitalize(), type_=MessageType.ERROR,
                                 body=self.i18n['kde.install.no_file'].format(bold(pkg.name)))
            return None

        chosen = files[0]

        if len(files) > 1:
            options = [InputOption(label=f"{f['name']}" + (f"  ·  {f['version']}" if f.get('version') else '')
                                   + (f"  ·  {int(f['size']) / 1000:.1f} MB" if str(f.get('size') or '').isdigit() else ''),
                                   value=str(idx)) for idx, f in enumerate(files)]
            select = SingleSelectComponent(type_=SelectViewType.RADIO, label='', options=options,
                                           default_option=options[0])

            if not watcher.request_confirmation(title=self.i18n['kde.install.choose_file.title'],
                                                body=self.i18n['kde.install.choose_file.body'].format(bold(pkg.name)),
                                                components=[select],
                                                confirmation_label=self.i18n['proceed'].capitalize(),
                                                deny_label=self.i18n['cancel'].capitalize()):
                return None

            chosen = files[int(select.get_selected())]

        target_dir = tempfile.mkdtemp(prefix='bauh-kde-')
        path = os.path.join(target_dir, os.path.basename(chosen['name']) or 'download')

        if self.context.file_downloader.download(file_url=chosen['url'], watcher=watcher, output_path=path,
                                                 cwd=target_dir):
            return path

    def install(self, pkg: KdeStoreItem, root_password: Optional[str], disk_loader: Optional[DiskCacheLoader],
                watcher: ProcessWatcher) -> TransactionResult:
        if not installer.is_supported(pkg.knsrc):
            return TransactionResult.fail()

        content = self.client.get_content(pkg.id)

        if not content:
            return TransactionResult.fail()

        path = self._download(pkg, content, watcher)

        if not path:
            return TransactionResult.fail()

        handler = ProcessHandler(watcher)
        watcher.change_substatus(self.i18n['kde.install.substatus'].format(bold(pkg.name)))

        if pkg.knsrc in installer.KPACKAGES:  # with kpackagetool6, like Plasma does
            plugin_id = installer.package_id(path)

            if not plugin_id:
                watcher.print(f"No KPackage metadata (metadata.json) found in '{os.path.basename(path)}'")
                return TransactionResult.fail()

            upgrade = os.path.isdir(installer.package_dir(pkg.knsrc, plugin_id))

            if not handler.handle_simple(installer.kpackage_install(pkg.knsrc, path, upgrade))[0]:
                return TransactionResult.fail()

            files = [f'{installer.package_dir(pkg.knsrc, plugin_id)}/metadata.json']
        else:  # color schemes, icon and cursor themes: archives extracted to their folder
            try:
                files = installer.extract(path, installer.ARCHIVES[pkg.knsrc])
            except Exception as e:
                watcher.print(f'Could not extract {os.path.basename(path)}: {e}')
                return TransactionResult.fail()

            for file in files:
                watcher.print(f'Installed: {file}')

        installer.registry_add(pkg.knsrc, content, files)  # Plasma, plasmoid-updater and bauh read it
        installed = next((e for e in store.read_registry((pkg.knsrc,)) if e['id'] == pkg.id), None)
        return TransactionResult(success=True, installed=[self._map_registry_entry(installed) if installed else pkg],
                                 removed=[])

    def uninstall(self, pkg: KdeStoreItem, root_password: Optional[str], watcher: ProcessWatcher,
                  disk_loader: Optional[DiskCacheLoader]) -> TransactionResult:
        entry = next((e for e in store.read_registry((pkg.knsrc,), include_stale=True) if e['id'] == pkg.id), None)

        if not entry or not installer.is_supported(pkg.knsrc):
            return TransactionResult.fail()

        files = entry.get('installedfiles') or []

        if pkg.knsrc in installer.KPACKAGES:
            plugin_id = installer.plugin_id_from_files(pkg.knsrc, files)

            if plugin_id and os.path.isdir(installer.package_dir(pkg.knsrc, plugin_id)):
                if not ProcessHandler(watcher).handle_simple(installer.kpackage_remove(pkg.knsrc, plugin_id))[0]:
                    return TransactionResult.fail()
        else:
            failed = installer.remove_files(files)

            for path in failed:
                watcher.print(f'Could not remove {path}')

            if failed:
                return TransactionResult.fail()

        installer.registry_remove(pkg.knsrc, pkg.id)
        return TransactionResult(success=True, installed=None, removed=[pkg])

    def get_managed_types(self) -> Set[Type[SoftwarePackage]]:
        return {KdeStoreItem}

    def get_info(self, pkg: KdeStoreItem) -> dict:
        return {'name': pkg.name, 'category': pkg.category, 'version': pkg.version,
                'latest_version': pkg.latest_version, 'author': pkg.author, 'homepage': pkg.homepage,
                'license': pkg.license, 'description': pkg.description, 'id': pkg.id}

    def get_screenshots(self, pkg: KdeStoreItem) -> Generator[str, None, None]:
        if pkg.icon_url:
            yield pkg.icon_url

    def get_history(self, pkg: KdeStoreItem) -> PackageHistory:
        raise Exception(f"'get_history' is not supported by {pkg.__class__.__name__}")

    def is_enabled(self) -> bool:
        return self.enabled

    def set_enabled(self, enabled: bool):
        self.enabled = enabled

    def can_work(self) -> Tuple[bool, Optional[str]]:
        if shutil.which('kpackagetool6'):
            return True, None

        return False, self.i18n['missing_dep'].format(dep=bold('kpackagetool6'))

    def requires_root(self, action: SoftwareAction, pkg: Optional[KdeStoreItem]) -> bool:
        return False

    def prepare(self, task_manager: Optional[TaskManager], root_password: Optional[str], internet_available: Optional[bool]):
        pass

    def list_updates(self, internet_available: bool) -> List[PackageUpdate]:
        if not internet_available:
            return []

        return [PackageUpdate(pkg_id=row['id'], version=row['available'], pkg_type='kde', name=row['name'])
                for row in self._check_updates()]

    def list_warnings(self, internet_available: bool) -> Optional[List[str]]:
        if not updater.get_path():
            return [self.i18n['kde.warning.no_updater'].format(bold('plasmoid-updater'))]

    def is_default_enabled(self) -> bool:
        return True

    def launch(self, pkg: KdeStoreItem):
        pass
