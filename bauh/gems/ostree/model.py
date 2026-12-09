from typing import Optional

from bauh.api.abstract.model import SoftwarePackage
from bauh.gems.ostree import get_icon_path


class OstreePackage(SoftwarePackage):
    """
    An RPM package layered on top of the rpm-ostree base image
    """

    def __init__(self, id: str, name: str, version: Optional[str] = None, description: Optional[str] = None,
                 installed: bool = False, layered: bool = False, pending: Optional[str] = None):
        """
        :param id: the name or local NEVRA requested to rpm-ostree
        :param layered: if the package was layered by the user (only these can be uninstalled)
        :param pending: 'install' or 'uninstall' when the change only applies after a reboot
        """
        super(OstreePackage, self).__init__(id=id, name=name, version=version, latest_version=version,
                                            description=description, installed=installed)
        self.layered = layered
        self.pending = pending

    def has_history(self):
        return False

    def has_info(self):
        return True

    def can_be_downgraded(self):
        return False

    def can_be_uninstalled(self):
        return self.installed and self.layered and self.pending != 'uninstall'

    def can_be_installed(self):
        return not self.installed

    def get_type(self):
        return 'ostree'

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
        return 'rpm-ostree'

    def supports_backup(self) -> bool:
        return False

    def get_display_name(self) -> str:
        return f'{self.name} *' if self.pending else self.name

    def __eq__(self, other):
        if isinstance(other, OstreePackage):
            return self.id == other.id

    def __hash__(self):
        return hash(self.id)
