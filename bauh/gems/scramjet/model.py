from typing import Optional, List

from bauh.api.abstract.model import SoftwarePackage
from bauh.gems.scramjet import get_icon_path


class ScramjetPackage(SoftwarePackage):
    """
    A program built from source by scramjet from a '.sjpkg' package (or a former '.scram' recipe)
    """

    def __init__(self, name: str, description: Optional[str] = None, installed: bool = False,
                 commit: Optional[str] = None, mode: Optional[str] = None, kind: Optional[str] = None,
                 installed_at: Optional[str] = None, recipe: Optional[str] = None, update: bool = False,
                 update_reasons: Optional[List[str]] = None, latest_version: Optional[str] = None):
        """
        :param commit: the source commit it was built from (shown as its version)
        :param mode: 'user' (~/.local) or 'system' (an rpm-ostree layer)
        :param kind: 'build' (built in the container), 'project' or 'prebuilt' ('cmake' or 'script' for '.scram' recipes)
        :param update_reasons: why it must be rebuilt (libraries changed, new upstream commits)
        """
        super(ScramjetPackage, self).__init__(id=name, name=name, version=commit,
                                              latest_version=latest_version or commit, description=description,
                                              installed=installed, update=update)
        self.commit = commit
        self.mode = mode
        self.kind = kind
        self.installed_at = installed_at
        self.recipe = recipe
        self.update_reasons = update_reasons or []

    def has_history(self):
        return False

    def has_info(self):
        return True

    def can_be_downgraded(self):
        return False

    def can_be_installed(self):
        return not self.installed

    def can_be_uninstalled(self):
        return self.installed

    def can_be_updated(self) -> bool:
        return self.installed and self.update

    def get_type(self):
        return 'scramjet'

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
        return 'ScramJet'

    def supports_backup(self) -> bool:
        return False

    def get_update_tip(self) -> Optional[str]:
        return '; '.join(self.update_reasons) if self.update_reasons else None

    def __eq__(self, other):
        if isinstance(other, ScramjetPackage):
            return self.id == other.id

    def __hash__(self):
        return hash(self.id)
