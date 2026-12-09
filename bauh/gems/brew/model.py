from typing import Optional

from bauh.api.abstract.model import SoftwarePackage
from bauh.gems.brew import get_icon_path


class BrewPackage(SoftwarePackage):

    def __init__(self, name: str, kind: str, version: Optional[str] = None, latest_version: Optional[str] = None,
                 description: Optional[str] = None, installed: bool = False, update: bool = False,
                 on_request: bool = True, pinned: bool = False, homepage: Optional[str] = None,
                 license: Optional[str] = None, tap: Optional[str] = None):
        """
        :param kind: 'formula' (casks are macOS only)
        :param on_request: if installed by the user, not as a dependency
        """
        super(BrewPackage, self).__init__(id=f'{kind}/{name}', name=name, version=version,
                                          latest_version=latest_version or version, description=description,
                                          installed=installed, update=update, license=license)
        self.kind = kind
        self.on_request = on_request
        self.pinned = pinned
        self.homepage = homepage
        self.tap = tap

    def has_history(self):
        return False

    def has_info(self):
        return True

    def can_be_downgraded(self):
        return False

    def is_update_ignored(self) -> bool:
        return self.pinned

    def get_type(self):
        return f'brew_{self.kind}'

    def get_default_icon_path(self):
        return get_icon_path()

    def get_type_icon_path(self):
        return self.get_default_icon_path()

    def is_application(self):
        return self.on_request

    def supports_disk_cache(self):
        return False

    def get_data_to_cache(self) -> dict:
        return {}

    def fill_cached_data(self, data: dict):
        pass

    def can_be_run(self) -> bool:
        return False

    def get_publisher(self) -> str:
        return self.tap or 'Homebrew'

    def supports_backup(self) -> bool:
        return False

    def __eq__(self, other):
        if isinstance(other, BrewPackage):
            return self.id == other.id

    def __hash__(self):
        return hash(self.id)
