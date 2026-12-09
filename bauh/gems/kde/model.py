from typing import Optional

from bauh.api.abstract.model import SoftwarePackage
from bauh.gems.kde import get_icon_path


class KdeStoreItem(SoftwarePackage):
    """
    A Plasma widget, theme, icon set... from the KDE Store
    """

    def __init__(self, id: str, name: str, knsrc: Optional[str], version: Optional[str] = None,
                 latest_version: Optional[str] = None, description: Optional[str] = None, installed: bool = False,
                 update: bool = False, icon_url: Optional[str] = None, author: Optional[str] = None,
                 homepage: Optional[str] = None, category: Optional[str] = None, license: Optional[str] = None):
        """
        :param id: the KDE Store id
        :param knsrc: the KNewStuff content type (e.g: 'plasmoids'). None when only 'plasmoid-updater' knows the item
        :param category: the store category label (or 'plasmoid-updater' type) for display
        """
        super(KdeStoreItem, self).__init__(id=id, name=name, version=version,
                                           latest_version=latest_version or version, description=description,
                                           installed=installed, update=update, icon_url=icon_url, license=license,
                                           categories=[category] if category else None)
        self.knsrc = knsrc
        self.author = author
        self.homepage = homepage
        self.category = category
        self.updater_name: Optional[str] = None  # the name 'plasmoid-updater' gives it (when it has an update)

    def has_history(self):
        return False

    def has_info(self):
        return True

    def can_be_downgraded(self):
        return False

    def can_be_installed(self):
        return not self.installed and bool(self.knsrc)

    def can_be_uninstalled(self):
        return self.installed and bool(self.knsrc)

    def get_type(self):
        # a single 'KDE Plasma' type: the kind of content (widget, icons, KWin effect...) is the category
        return 'kde'

    def get_default_icon_path(self):
        return get_icon_path()

    def get_type_icon_path(self):
        return get_icon_path()

    def is_application(self):
        return True

    def supports_disk_cache(self):
        return False

    def get_data_to_cache(self) -> dict:
        return {}

    def fill_cached_data(self, data: dict):
        pass

    def can_be_run(self) -> bool:
        return False

    def get_publisher(self) -> str:
        return self.author

    def supports_backup(self) -> bool:
        return False

    def has_screenshots(self) -> bool:
        return bool(self.icon_url)

    def __eq__(self, other):
        if isinstance(other, KdeStoreItem):
            return self.id == other.id

    def __hash__(self):
        return hash(self.id)
