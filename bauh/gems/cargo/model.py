from typing import Optional, List

from bauh.api.abstract.model import SoftwarePackage
from bauh.gems.cargo import get_icon_path


class CargoPackage(SoftwarePackage):
    """
    A Rust program installed with 'cargo install'
    """

    def __init__(self, name: str, version: Optional[str] = None, latest_version: Optional[str] = None,
                 description: Optional[str] = None, installed: bool = False, update: bool = False,
                 homepage: Optional[str] = None, repository: Optional[str] = None, license: Optional[str] = None,
                 bins: Optional[List[str]] = None, source: str = 'registry', downloads: Optional[int] = None):
        """
        :param bins: the programs the crate installs
        :param source: where it was installed from: 'registry' (crates.io), 'git' or 'path'
        """
        super(CargoPackage, self).__init__(id=name, name=name, version=version,
                                           latest_version=latest_version or version, description=description,
                                           installed=installed, update=update, license=license)
        self.homepage = homepage
        self.repository = repository
        self.bins = bins or []
        self.source = source
        self.downloads = downloads

    def has_history(self):
        return False

    def has_info(self):
        return True

    def can_be_downgraded(self):
        return False

    def can_be_installed(self):
        return not self.installed

    def can_be_updated(self) -> bool:
        return self.installed and self.update and self.source == 'registry'

    def get_type(self):
        return 'cargo'

    def get_default_icon_path(self):
        return get_icon_path()

    def get_type_icon_path(self):
        return self.get_default_icon_path()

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
        return 'crates.io' if self.source == 'registry' else self.source

    def supports_backup(self) -> bool:
        return False

    def __eq__(self, other):
        if isinstance(other, CargoPackage):
            return self.id == other.id

    def __hash__(self):
        return hash(self.id)
