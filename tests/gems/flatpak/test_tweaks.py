import os
import tempfile
from unittest import TestCase
from unittest.mock import Mock, patch

from bauh.gems.flatpak import tweaks
from bauh.gems.flatpak.model import FlatpakApplication

OVERRIDES = """[Context]
filesystems=/mnt/games;~/Giochi;
unset-environment=OLD;

[Environment]
MANGOHUD=1
OLD=
"""


class TweaksTest(TestCase):

    def test_parse_overrides(self):
        env, filesystems = tweaks.parse_overrides(OVERRIDES)
        self.assertEqual({'MANGOHUD': '1'}, env)
        self.assertEqual(['/mnt/games', '~/Giochi'], filesystems)

    def test_parse_overrides__empty(self):
        self.assertEqual(({}, []), tweaks.parse_overrides(''))

    def test_fdo_branch__freedesktop_runtime(self):
        with patch.object(tweaks, '_run', return_value=(0, 'org.freedesktop.Platform/x86_64/26.08\n')):
            self.assertEqual('26.08', tweaks.fdo_branch('com.valvesoftware.Steam', 'user'))

    def test_fdo_branch__gnome_runtime(self):
        metadata = '[Runtime]\nname=org.gnome.Platform\n\n[Extension org.freedesktop.Platform.GL]\nversions = 25.08;25.08-extra;1.4\nversion = 1.4\n\n[Extension x]\n'
        answers = [(0, 'org.gnome.Platform/x86_64/50\n'), (0, metadata)]

        with patch.object(tweaks, '_run', side_effect=lambda args: answers.pop(0)):
            self.assertEqual('25.08', tweaks.fdo_branch('net.lutris.Lutris', 'system'))

    def test_extension_ref(self):
        self.assertEqual('org.freedesktop.Platform.VulkanLayer.MangoHud/x86_64/26.08',
                         tweaks.extension_ref(tweaks.MANGOHUD, '26.08', 'x86_64'))
        self.assertEqual('com.obsproject.Studio.Plugin.OBSVkCapture/x86_64/stable',
                         tweaks.extension_ref(tweaks.OBS_PLUGIN, '26.08', 'x86_64'))
        self.assertIsNone(tweaks.extension_ref(tweaks.MANGOHUD, None, 'x86_64'))

    def test_override_args(self):
        self.assertEqual(['--env=ELECTRON_OZONE_PLATFORM_HINT=auto', '--socket=wayland'],
                         tweaks.WAYLAND.override_args(True))
        self.assertEqual(['--unset-env=ELECTRON_OZONE_PLATFORM_HINT'], tweaks.WAYLAND.override_args(False))

    def test_store(self):
        with tempfile.TemporaryDirectory() as d:
            store = tweaks.TweaksStore(f'{d}/sub/tweaks.json')
            self.assertIsNone(store.games_dir('x'))
            store.set_games_dir('x', '/mnt/games')
            self.assertEqual('/mnt/games', store.games_dir('x'))

    def test_model_has_tweaks(self):
        self.assertTrue(FlatpakApplication(id='com.valvesoftware.Steam', installed=True).has_tweaks())
        self.assertFalse(FlatpakApplication(id='com.valvesoftware.Steam', installed=False).has_tweaks())
        self.assertFalse(FlatpakApplication(id='org.kde.kate', installed=True).has_tweaks())


class ConfigureTweaksTest(TestCase):
    """ only what the user changed is applied """

    def _run(self, chosen, games_dir=None, env=None, installed_refs=()):
        from bauh.gems.flatpak.controller import FlatpakManager
        context = Mock()
        context.i18n = Mock(__getitem__=lambda _, k: k + ' {}')
        context.is_system_x86_64.return_value = True
        manager = FlatpakManager(context)
        pkg = FlatpakApplication(id='com.valvesoftware.Steam', name='Steam', installed=True, installation='user',
                                 arch='x86_64', origin='flathub')
        watcher = Mock()

        def confirm(**kwargs):
            form = kwargs['components'][0]
            select = form.components[-1]
            select.values = {o for o in select.options if o.value in chosen}

            if games_dir is not None:
                form.components[0].file_path = games_dir

            return True

        watcher.request_confirmation.side_effect = confirm
        processes = []

        with tempfile.TemporaryDirectory() as d, \
                patch('bauh.gems.flatpak.controller.FLATPAK_CONFIG_DIR', d), \
                patch.object(tweaks, 'read_overrides', return_value=(env or {}, [])), \
                patch.object(tweaks, 'fdo_branch', return_value='26.08'), \
                patch.object(tweaks, 'is_installed', side_effect=lambda ref, inst: ref in installed_refs), \
                patch.object(tweaks, 'override_process', side_effect=lambda app, args: processes.append(('override', args))), \
                patch.object(tweaks, 'install_extension', side_effect=lambda ref, inst, remote: processes.append(('install', ref, remote))), \
                patch.object(tweaks, 'uninstall_extension', side_effect=lambda ref, inst: processes.append(('uninstall', ref))), \
                patch('bauh.gems.flatpak.flatpak.list_remotes', return_value={'user': {'flathub'}, 'system': set()}), \
                patch('bauh.gems.flatpak.controller.ProcessHandler') as handler:
            handler.return_value.handle_simple.return_value = (True, '')
            self.assertTrue(manager.configure_tweaks(pkg, None, watcher))

        return processes

    def test_nothing_changed__nothing_applied(self):
        mangohud = 'org.freedesktop.Platform.VulkanLayer.MangoHud/x86_64/26.08'
        self.assertEqual([], self._run({'mangohud', 'mangohud_env'}, env={'MANGOHUD': '1'}, installed_refs={mangohud}))

    def test_changes(self):
        mangohud = 'org.freedesktop.Platform.VulkanLayer.MangoHud/x86_64/26.08'
        processes = self._run({'gamescope', 'mangohud_env'}, games_dir='/mnt/games', installed_refs={mangohud})
        self.assertIn(('uninstall', mangohud), processes)  # unticked
        self.assertIn(('install', 'org.freedesktop.Platform.VulkanLayer.gamescope/x86_64/26.08', 'flathub'), processes)
        self.assertIn(('override', ['--env=MANGOHUD=1']), processes)
        self.assertIn(('override', ['--filesystem=/mnt/games']), processes)
        self.assertEqual(4, len(processes))
