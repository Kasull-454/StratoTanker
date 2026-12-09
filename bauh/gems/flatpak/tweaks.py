"""
Ready-made workarounds for specific Flatpak applications (like EasyFlatpak's): Vulkan layers for games (MangoHud,
Gamescope, OBS VkCapture), the games folder, native Wayland for Electron apps...

They are applied as user overrides ('flatpak override --user', which also apply to system installations) and as
Flatpak extensions installed next to the application.
"""
import configparser
import json
import os
import re
import subprocess
from typing import Dict, List, Optional, Tuple

from bauh.commons.system import SimpleProcess, gen_env

ENV, EXTENSION, FILESYSTEM = 'env', 'extension', 'filesystem'
RE_FDO_BRANCH = re.compile(r'\b(\d{2}\.\d{2})\b')


class Tweak:

    def __init__(self, key: str, kind: str, env: Optional[Dict[str, str]] = None, extension: Optional[str] = None,
                 extension_branch: Optional[str] = None, extra_args: Tuple[str, ...] = ()):
        """
        :param key: also the i18n key suffix ('flatpak.tweak.<key>')
        :param env: (ENV) the variables set when enabled
        :param extension: (EXTENSION) the extension id; its branch is the app's freedesktop runtime version unless
                          'extension_branch' is given
        :param extra_args: (ENV) other 'flatpak override' arguments added when enabled (e.g. '--socket=wayland')
        """
        self.key = key
        self.kind = kind
        self.env = env or {}
        self.extension = extension
        self.extension_branch = extension_branch
        self.extra_args = extra_args

    def override_args(self, enable: bool) -> List[str]:
        if enable:
            return [*(f'--env={k}={v}' for k, v in self.env.items()), *self.extra_args]

        return [f'--unset-env={k}' for k in self.env]


GAMES_DIR = Tweak('games_dir', FILESYSTEM)
MANGOHUD = Tweak('mangohud', EXTENSION, extension='org.freedesktop.Platform.VulkanLayer.MangoHud')
MANGOHUD_ON = Tweak('mangohud_env', ENV, env={'MANGOHUD': '1'})
GAMESCOPE = Tweak('gamescope', EXTENSION, extension='org.freedesktop.Platform.VulkanLayer.gamescope')
VKCAPTURE = Tweak('vkcapture', EXTENSION, extension='org.freedesktop.Platform.VulkanLayer.OBSVkCapture')
VKCAPTURE_ON = Tweak('vkcapture_env', ENV, env={'OBS_VKCAPTURE': '1'})
WAYLAND = Tweak('electron_wayland', ENV, env={'ELECTRON_OZONE_PLATFORM_HINT': 'auto'}, extra_args=('--socket=wayland',))
OBS_PLUGIN = Tweak('obs_vkcapture_plugin', EXTENSION, extension='com.obsproject.Studio.Plugin.OBSVkCapture',
                   extension_branch='stable')

GAMING = (GAMES_DIR, MANGOHUD, MANGOHUD_ON, GAMESCOPE, VKCAPTURE, VKCAPTURE_ON)
EMULATOR = (MANGOHUD, MANGOHUD_ON, GAMESCOPE, VKCAPTURE, VKCAPTURE_ON)

CATALOG: Dict[str, Tuple[Tweak, ...]] = {
    **{app: GAMING for app in ('com.valvesoftware.Steam', 'com.heroicgameslauncher.hgl', 'net.lutris.Lutris',
                               'com.usebottles.bottles', 'io.github.Faugus.faugus-launcher',
                               'org.prismlauncher.PrismLauncher', 'com.vysp3r.ProtonPlus')},
    **{app: EMULATOR for app in ('org.libretro.RetroArch', 'net.pcsx2.PCSX2', 'net.rpcs3.RPCS3',
                                 'org.DolphinEmu.dolphin-emu', 'org.ryujinx.Ryujinx', 'info.cemu.Cemu',
                                 'org.duckstation.DuckStation', 'app.xemu.xemu', 'org.ppsspp.PPSSPP')},
    **{app: (WAYLAND,) for app in ('com.discordapp.Discord', 'dev.vencord.Vesktop', 'com.spotify.Client',
                                   'md.obsidian.Obsidian', 'com.visualstudio.code', 'com.bitwarden.desktop',
                                   'org.signal.Signal', 'com.slack.Slack', 'im.riot.Riot',
                                   'com.github.IsmaelMartinez.teams_for_linux', 'io.github.mimbrero.WhatsAppDesktop',
                                   'net.cozic.joplin_desktop', 'com.github.th_ch.youtube_music')},
    'com.obsproject.Studio': (OBS_PLUGIN,),
}


def get_tweaks(app_id: str) -> Tuple[Tweak, ...]:
    return CATALOG.get(app_id, ())


def _run(args: List[str]) -> Tuple[int, str]:
    res = subprocess.run(['flatpak', *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         stdin=subprocess.DEVNULL, env=gen_env())
    return res.returncode, res.stdout.decode(errors='replace')


def parse_overrides(content: str) -> Tuple[Dict[str, str], List[str]]:
    """ (environment, filesystems) of a 'flatpak override --show' output, without the unset variables """
    parser = configparser.ConfigParser(interpolation=None, strict=False, delimiters=('=',))
    parser.optionxform = str

    try:
        parser.read_string(content)
    except configparser.Error:
        return {}, []

    env = dict(parser['Environment']) if parser.has_section('Environment') else {}
    unset, filesystems = set(), []

    if parser.has_section('Context'):
        unset = {v for v in parser['Context'].get('unset-environment', '').split(';') if v}
        filesystems = [v for v in parser['Context'].get('filesystems', '').split(';') if v]

    return {k: v for k, v in env.items() if k not in unset}, filesystems


def read_overrides(app_id: str) -> Tuple[Dict[str, str], List[str]]:
    return parse_overrides(_run(['override', '--user', '--show', app_id])[1])


def fdo_branch(app_id: str, installation: str) -> Optional[str]:
    """ the freedesktop runtime version of an app (the branch of its Vulkan layer extensions), e.g. '25.08' """
    runtime = _run(['info', f'--{installation}', '--show-runtime', app_id])[1].strip()  # e.g. org.gnome.Platform/x86_64/50

    if not runtime:
        return None

    if runtime.startswith('org.freedesktop.Platform/'):
        return runtime.split('/')[-1]

    for level in (installation, 'system' if installation == 'user' else 'user'):  # GNOME / KDE runtimes
        code, metadata = _run(['info', f'--{level}', '-m', runtime])

        if code == 0:
            section = metadata.split('[Extension org.freedesktop.Platform.GL]', 1)

            if len(section) == 2:
                match = RE_FDO_BRANCH.search(section[1].split('[', 1)[0])

                if match:
                    return match.group(1)


def extension_ref(tweak: Tweak, branch: Optional[str], arch: str) -> Optional[str]:
    branch = tweak.extension_branch or branch
    return f'{tweak.extension}/{arch}/{branch}' if branch else None


def is_installed(ref: str, installation: str) -> bool:
    return _run(['info', f'--{installation}', ref])[0] == 0


def override_process(app_id: str, args: List[str]) -> SimpleProcess:
    return SimpleProcess(['flatpak', 'override', '--user', *args, app_id])


def install_extension(ref: str, installation: str, remote: Optional[str]) -> SimpleProcess:
    return SimpleProcess(['flatpak', 'install', '-y', '--noninteractive', f'--{installation}',
                          *([remote] if remote else []), ref])


def uninstall_extension(ref: str, installation: str) -> SimpleProcess:
    return SimpleProcess(['flatpak', 'uninstall', '-y', '--noninteractive', f'--{installation}', ref])


class TweaksStore:
    """ what bauh set that 'flatpak override' cannot tell apart (e.g. which folder is the games folder) """

    def __init__(self, path: str):
        self.path = path

    def read(self) -> dict:
        try:
            with open(self.path) as f:
                return json.load(f) or {}
        except (OSError, ValueError):
            return {}

    def games_dir(self, app_id: str) -> Optional[str]:
        return (self.read().get(app_id) or {}).get('games_dir')

    def set_games_dir(self, app_id: str, path: Optional[str]):
        data = self.read()
        data.setdefault(app_id, {})['games_dir'] = path
        os.makedirs(os.path.dirname(self.path), exist_ok=True)

        with open(self.path, 'w') as f:
            json.dump(data, f, indent=2)
