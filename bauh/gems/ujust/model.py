from bauh.api.abstract.model import SoftwarePackage
from bauh.gems.ujust import get_icon_path
from bauh.gems.ujust.updates import PendingUpdate


class UjustUpdate(SoftwarePackage):
    """
    Something 'ujust update' would update
    """

    def __init__(self, pending: PendingUpdate):
        super(UjustUpdate, self).__init__(id=pending.id, name=pending.name, version=pending.version,
                                          latest_version=pending.latest_version, description=pending.description,
                                          installed=True, update=True)
        self.component = pending.component

    def has_history(self):
        return False

    def has_info(self):
        return True

    def can_be_downgraded(self):
        return False

    def can_be_uninstalled(self):
        return False

    def can_be_installed(self):
        return False

    def get_type(self):
        return f'ujust_{self.component}'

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
        return 'ujust'

    def supports_backup(self) -> bool:
        return False

    def __eq__(self, other):
        if isinstance(other, UjustUpdate):
            return self.id == other.id

    def __hash__(self):
        return hash(self.id)
