"""
Worker threads of StratoTanker that bauh's Qt interface does not have (they follow the same ProcessWatcher rules).
"""
import traceback
from typing import List, Tuple, Optional

from bauh.api.abstract.controller import SoftwareManager
from bauh.api.abstract.model import SoftwarePackage
from bauh.commons.html import bold
from bauh.view.qt.thread import AsyncAction
from bauh.view.util.translation import I18n


class InstallBundle(AsyncAction):
    """ installs the programs of a bundle one after the other; the Flatpak ones with ready-made workarounds get
    the workarounds form of the Flatpak gem afterwards """

    def __init__(self, i18n: I18n):
        super(InstallBundle, self).__init__(i18n=i18n)
        self.name: Optional[str] = None
        self.items: List[Tuple[SoftwareManager, SoftwarePackage]] = []
        self.root_pwd: Optional[str] = None

    def run(self):
        installed, failed = [], []
        total = len(self.items)

        for idx, (man, pkg) in enumerate(self.items):
            if self.should_stop():
                break

            self.change_status(f'{self.name}: {pkg.name} ({idx + 1} di {total})')
            self.change_progress(int(idx * 100 / max(1, total)))
            self.print(f'\n>>> {pkg.name}\n')

            try:
                if pkg.installed:
                    self.print(f'{pkg.name}: già installato')
                    ok = True
                else:
                    ok = bool(man.install(pkg, self.root_pwd, None, self).success)
            except Exception:
                traceback.print_exc()
                ok = False

            if not ok:
                failed.append(pkg.name)
                continue

            installed.append(pkg)
            pkg.installed = True

            if hasattr(man, 'configure_tweaks') and getattr(pkg, 'gem_name', '') == 'flatpak':
                try:
                    from bauh.gems.flatpak import tweaks

                    if tweaks.get_tweaks(pkg.id):
                        man.configure_tweaks(pkg, self.root_pwd, self)
                except Exception:
                    traceback.print_exc()

        self.change_progress(100)

        if failed:
            self.show_message(title=self.name or '', body='Non installati: ' + ', '.join(bold(f) for f in failed))

        self.notify_finished({'success': not failed, 'installed': installed, 'failed': failed})
        self.items, self.root_pwd = [], None
