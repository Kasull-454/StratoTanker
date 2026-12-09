"""
Reads the KDE Plasma color scheme ('kdeglobals') so bauh can follow the system colors.

It works without the Plasma platform theme plugin (e.g. a PyQt6 wheel with its own Qt): the colors come straight
from the configuration files that Plasma writes when the user picks a color scheme.
"""
import os
import re
from typing import Dict, List, Optional, Tuple

RGB = Tuple[int, int, int]

THEME_KEY = 'plasma'

# KColorScheme groups bauh uses
GROUPS = ('View', 'Window', 'Button', 'Selection', 'Tooltip')

# Breeze Light: what Plasma shows when 'kdeglobals' has no color (the default scheme is never written to the file)
BREEZE_LIGHT = {
    'View': {'BackgroundNormal': (255, 255, 255), 'BackgroundAlternate': (247, 247, 247),
             'ForegroundNormal': (35, 38, 41), 'ForegroundInactive': (112, 125, 138),
             'ForegroundLink': (41, 128, 185), 'ForegroundVisited': (155, 89, 182),
             'ForegroundNegative': (218, 68, 83), 'ForegroundNeutral': (246, 116, 0),
             'ForegroundPositive': (39, 174, 96), 'DecorationFocus': (61, 174, 233)},
    'Window': {'BackgroundNormal': (239, 240, 241), 'BackgroundAlternate': (227, 229, 231),
               'ForegroundNormal': (35, 38, 41), 'ForegroundInactive': (112, 125, 138)},
    'Button': {'BackgroundNormal': (252, 252, 252), 'BackgroundAlternate': (163, 212, 250),
               'ForegroundNormal': (35, 38, 41), 'ForegroundInactive': (112, 125, 138),
               'DecorationFocus': (61, 174, 233)},
    'Selection': {'BackgroundNormal': (61, 174, 233), 'BackgroundAlternate': (163, 212, 250),
                  'ForegroundNormal': (255, 255, 255), 'ForegroundInactive': (112, 125, 138)},
    'Tooltip': {'BackgroundNormal': (247, 247, 247), 'ForegroundNormal': (35, 38, 41),
                'ForegroundInactive': (112, 125, 138)}
}

RE_SECTION = re.compile(r'^\[(.+)]$')
RE_KEY = re.compile(r'^([^=\[]+)(\[[^]]*])?\s*=(.*)$')
RE_ICON = re.compile(r'@icons_dir/([\w\-.]+\.svg)')

# icons the dark theme (Darcula) names differently
DARK_ICON_ALIASES = {'upgrade.svg': 'update.svg'}


def is_plasma_session() -> bool:
    desktops = os.getenv('XDG_CURRENT_DESKTOP', '') + ':' + os.getenv('XDG_SESSION_DESKTOP', '')
    return 'KDE' in desktops.upper().split(':') or bool(os.getenv('KDE_FULL_SESSION'))


def get_config_files() -> List[str]:
    """ 'kdeglobals' files from the lowest to the highest priority """
    config_home = os.getenv('XDG_CONFIG_HOME') or os.path.expanduser('~/.config')
    config_dirs = [d for d in (os.getenv('XDG_CONFIG_DIRS') or '/etc/xdg').split(':') if d]
    return [f'{d}/kdeglobals' for d in reversed(config_dirs)] + [f'{config_home}/kdeglobals']


def get_user_config_file() -> str:
    return get_config_files()[-1]


def parse_color(value: str) -> Optional[RGB]:
    value = value.strip()

    if value.startswith('#') and len(value) in (7, 9):  # '#rrggbb' or '#aarrggbb'
        try:
            return tuple(int(value[i:i + 2], 16) for i in range(len(value) - 6, len(value), 2))
        except ValueError:
            return None

    parts = value.split(',')

    if len(parts) in (3, 4):
        try:
            rgb = tuple(int(p.strip()) for p in parts[0:3])
        except ValueError:
            return None

        if all(0 <= c <= 255 for c in rgb):
            return rgb


def parse_kdeglobals(content: str) -> Dict[str, Dict[str, RGB]]:
    """ returns the colors of the main sections '[Colors:<group>]' (sub-sections like '[Inactive]' are ignored) """
    colors, current = {}, None

    for line in content.splitlines():
        line = line.strip()

        if not line or line.startswith('#'):
            continue

        section = RE_SECTION.match(line)

        if section:
            name = section.group(1)
            current = name[7:] if name.startswith('Colors:') and '][' not in name else None
            continue

        if current:
            key = RE_KEY.match(line)

            if key:
                color = parse_color(key.group(3))

                if color:
                    colors.setdefault(current, {})[key.group(1).strip()] = color

    return colors


class ColorScheme:

    def __init__(self, colors: Dict[str, Dict[str, RGB]]):
        self.colors = colors

    def get(self, group: str, role: str) -> RGB:
        color = self.colors.get(group, {}).get(role)

        if color:
            return color

        if group not in ('View', 'Window') and role.startswith('Foreground') and role != 'ForegroundNormal':
            color = self.colors.get('View', {}).get(role)  # e.g. 'Positive' / 'Negative' are shared among groups

            if color:
                return color

        default = BREEZE_LIGHT.get(group, {}).get(role) or BREEZE_LIGHT['View'].get(role)
        return default if default else BREEZE_LIGHT['View']['ForegroundNormal']

    def is_dark(self) -> bool:
        return luminance(self.get('Window', 'BackgroundNormal')) < 0.5

    @classmethod
    def read(cls, files: Optional[List[str]] = None) -> Optional['ColorScheme']:
        """ returns None if no 'kdeglobals' file exists """
        colors, found = {}, False

        for path in (files if files is not None else get_config_files()):
            if os.path.isfile(path):
                found = True

                try:
                    with open(path, encoding='utf-8', errors='replace') as f:
                        file_colors = parse_kdeglobals(f.read())
                except OSError:
                    continue

                for group, roles in file_colors.items():
                    colors.setdefault(group, {}).update(roles)

        return cls(colors) if found else None


def luminance(rgb: RGB) -> float:
    return (0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]) / 255


def contrast(rgb: RGB, other: RGB) -> float:
    """ WCAG contrast ratio (1 to 21) """
    def _relative(c: RGB) -> float:
        lin = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in (x / 255 for x in c)]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]

    lighter, darker = sorted((_relative(rgb), _relative(other)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def readable_on(background: RGB, preferred: Optional[RGB] = None) -> RGB:
    """ 'preferred' if it is readable on 'background', otherwise white or black (the one with more contrast) """
    if preferred and contrast(preferred, background) >= 3:
        return preferred

    white, black = (255, 255, 255), (0, 0, 0)
    return white if contrast(white, background) >= contrast(black, background) else black


def mix(color: RGB, other: RGB, ratio: float) -> RGB:
    return tuple(round(c + (o - c) * ratio) for c, o in zip(color, other))


def to_hex(rgb: RGB) -> str:
    return '#{:02x}{:02x}{:02x}'.format(*rgb)


def gen_theme_vars(scheme: ColorScheme) -> Dict[str, str]:
    """ the variables of the 'plasma' theme mapped to the scheme colors """
    get = scheme.get
    window_bg, window_fg = get('Window', 'BackgroundNormal'), get('Window', 'ForegroundNormal')
    view_bg, view_fg = get('View', 'BackgroundNormal'), get('View', 'ForegroundNormal')
    accent, accent_fg = get('Selection', 'BackgroundNormal'), get('Selection', 'ForegroundNormal')
    positive, negative = get('View', 'ForegroundPositive'), get('View', 'ForegroundNegative')
    neutral, inactive = get('View', 'ForegroundNeutral'), get('View', 'ForegroundInactive')

    return {k: to_hex(v) if isinstance(v, tuple) else v for k, v in {
        'border.color': mix(window_bg, window_fg, 0.25),
        'button_ok.border.color': get('View', 'DecorationFocus'),
        'button_ok.background.color': accent,
        'button_ok.font.color': readable_on(accent, accent_fg),
        'button_upgrade.disabled.background.color': neutral,
        'color.blue': accent,
        'color.green': positive,
        'color.grey': inactive,
        'color.grey_light': mix(window_bg, window_fg, 0.35),
        'color.red': negative,
        'color.warning': neutral,
        'console.background.color': view_bg,
        'console.font.color': view_fg,
        'disabled.color': mix(window_bg, window_fg, 0.35),
        'error.color': negative,
        'field.background.color': view_bg,
        'field.disabled.background.color': 'transparent',
        'font.color': window_fg,
        'history.version.focus.color': readable_on(positive if luminance(positive) > luminance(negative) else negative),
        'history.version.outdated': negative,
        'history.version.updated': positive,
        'progressbar.fill.color': accent,
        'menu.item.selected.background.color': accent,
        'menu.item.selected.font.color': readable_on(accent, accent_fg),
        'outer_widget.background.color': get('View', 'BackgroundAlternate'),
        'table.app_publisher.unknown.font.color': negative,
        'table.app_version.update.color': positive,
        'table.app_version.update.weight': 'bold',
        'table.app_version.update_ignored.color': negative,
        'table.bt_install.background.color': positive,
        'table.bt_install.font.color': readable_on(positive),
        'table.bt_uninstall.background.color': negative,
        'task.background.color': 'transparent',
        'task.done.color': inactive,
        'tooltip.background.color': get('Tooltip', 'BackgroundNormal'),
        'tooltip.font.color': get('Tooltip', 'ForegroundNormal'),
        'upgrade.color': positive,
        # Dux-like layout: cards, pill fields and chips tinted with the accent color
        'dux.page': window_bg,
        'dux.header': mix(window_bg, window_fg, 0.07),
        'dux.card': mix(window_bg, window_fg, 0.05),
        'dux.card.hover': mix(mix(window_bg, window_fg, 0.05), accent, 0.14),
        'dux.field': mix(window_bg, window_fg, 0.09),
        'dux.muted': mix(window_fg, window_bg, 0.35),
        'dux.accent': accent,
        'dux.accent.font': readable_on(accent, accent_fg),
        'dux.accent.soft': mix(window_bg, accent, 0.35),
        'dux.accent.soft.font': readable_on(mix(window_bg, accent, 0.35), accent),
        'dux.chip': mix(window_bg, accent, 0.3),
        'dux.chip.font': readable_on(mix(window_bg, accent, 0.3), window_fg),
        'dux.negative.soft': mix(window_bg, negative, 0.3),
        'dux.negative.soft.font': readable_on(mix(window_bg, negative, 0.3), negative)
    }.items()}


# white icons drawn over a colored background: the variable of the background color
TINTED_ICONS = {'update.svg': 'upgrade.color', 'exclamation.svg': 'button_upgrade.disabled.background.color'}
RE_WHITE_FILL = re.compile(r'#(ffffff|fff)\b', re.IGNORECASE)


def write_tinted_icon(source: str, color: str, dest_dir: str) -> Optional[str]:
    """ copies the white icon 'source' to 'dest_dir' painted with 'color' ('#rrggbb'). Returns the new path """
    dest = f"{dest_dir}/{color.lstrip('#')}_{os.path.basename(source)}"

    if os.path.isfile(dest):
        return dest

    try:
        with open(source) as f:
            svg = f.read()

        os.makedirs(dest_dir, exist_ok=True)

        with open(dest, 'w') as f:
            f.write(RE_WHITE_FILL.sub(color, svg))
    except OSError:
        return None

    return dest


def resolve_icons(theme_str: str, dark: bool, light_dir: str, dark_dir: str,
                  theme_vars: Optional[Dict[str, str]] = None, tinted_dir: Optional[str] = None) -> str:
    """
    replaces '@icons_dir/<icon>.svg' with the dark or light variant of the icon (the light one if missing).
    The icons in TINTED_ICONS are painted with a color readable on their background when 'theme_vars' and
    'tinted_dir' are given.
    """
    def _resolve(match: re.Match) -> str:
        name = match.group(1)
        bg_var = TINTED_ICONS.get(name)

        if bg_var and theme_vars and tinted_dir and theme_vars.get(bg_var, '').startswith('#'):
            color = to_hex(readable_on(parse_color(theme_vars[bg_var])))

            if color == '#ffffff':
                return f'{light_dir}/{name}'

            tinted = write_tinted_icon(f'{light_dir}/{name}', color, tinted_dir)

            if tinted:
                return tinted

        if dark:
            for candidate in (name, DARK_ICON_ALIASES.get(name)):
                if candidate and os.path.isfile(f'{dark_dir}/{candidate}'):
                    return f'{dark_dir}/{candidate}'

        return f'{light_dir}/{name}'

    return RE_ICON.sub(_resolve, theme_str)
