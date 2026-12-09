import os
import tempfile
from unittest import TestCase
from unittest.mock import patch

from bauh.view.util import kde_colors
from bauh.view.util.kde_colors import ColorScheme, parse_color, parse_kdeglobals, gen_theme_vars, resolve_icons

KDEGLOBALS = """
[General]
ColorScheme=BreezeDark

[Colors:View]
BackgroundNormal=20,22,24
BackgroundAlternate=29,31,34
ForegroundNormal=252,252,252
ForegroundPositive=39,174,96
ForegroundNegative=218,68,83,255

[Colors:Header][Inactive]
BackgroundNormal=1,2,3

[Colors:Window]
BackgroundNormal=32,35,38
ForegroundNormal=252,252,252

[Colors:Selection]
BackgroundNormal=61,174,233
ForegroundNormal[$e]=255,255,255

[WM]
activeBackground=39,44,49
"""


class ParseTest(TestCase):

    def test_parse_color__rgb_and_rgba(self):
        self.assertEqual((1, 2, 3), parse_color('1,2,3'))
        self.assertEqual((1, 2, 3), parse_color(' 1, 2, 3, 128 '))

    def test_parse_color__hex(self):
        self.assertEqual((0x3d, 0xae, 0xe9), parse_color('#3daee9'))
        self.assertEqual((0x3d, 0xae, 0xe9), parse_color('#ff3daee9'))

    def test_parse_color__invalid(self):
        self.assertIsNone(parse_color('a,b,c'))
        self.assertIsNone(parse_color('300,0,0'))
        self.assertIsNone(parse_color('1,2'))

    def test_parse_kdeglobals__only_main_color_sections(self):
        colors = parse_kdeglobals(KDEGLOBALS)
        self.assertEqual({'View', 'Window', 'Selection'}, set(colors.keys()))
        self.assertEqual((20, 22, 24), colors['View']['BackgroundNormal'])
        self.assertEqual((218, 68, 83), colors['View']['ForegroundNegative'])
        self.assertEqual((255, 255, 255), colors['Selection']['ForegroundNormal'])


class ColorSchemeTest(TestCase):

    def test_get__falls_back_to_breeze_light(self):
        scheme = ColorScheme({})
        self.assertEqual(kde_colors.BREEZE_LIGHT['Window']['BackgroundNormal'], scheme.get('Window', 'BackgroundNormal'))
        self.assertFalse(scheme.is_dark())

    def test_get__shared_foregrounds_come_from_view(self):
        scheme = ColorScheme(parse_kdeglobals(KDEGLOBALS))
        self.assertEqual((218, 68, 83), scheme.get('Button', 'ForegroundNegative'))

    def test_is_dark(self):
        self.assertTrue(ColorScheme(parse_kdeglobals(KDEGLOBALS)).is_dark())

    def test_read__user_file_overrides_system_file(self):
        with tempfile.TemporaryDirectory() as d:
            system, user = f'{d}/system', f'{d}/user'

            with open(system, 'w') as f:
                f.write('[Colors:Window]\nBackgroundNormal=1,1,1\nForegroundNormal=2,2,2\n')

            with open(user, 'w') as f:
                f.write('[Colors:Window]\nBackgroundNormal=9,9,9\n')

            scheme = ColorScheme.read([system, user])
            self.assertEqual((9, 9, 9), scheme.get('Window', 'BackgroundNormal'))
            self.assertEqual((2, 2, 2), scheme.get('Window', 'ForegroundNormal'))

    def test_read__no_file(self):
        self.assertIsNone(ColorScheme.read(['/nonexistent/kdeglobals']))


class ThemeTest(TestCase):

    def test_gen_theme_vars__defines_every_var_of_the_plasma_theme(self):
        vars_file = os.path.join(os.path.dirname(kde_colors.__file__), '../resources/style/plasma/plasma.vars')

        with open(vars_file) as f:
            theme_vars = {line.split('=')[0].strip() for line in f if '=' in line}

        generated = gen_theme_vars(ColorScheme(parse_kdeglobals(KDEGLOBALS)))
        self.assertEqual(set(), theme_vars - set(generated.keys()))
        self.assertEqual('#3daee9', generated['button_ok.background.color'])
        self.assertEqual('#da4453', generated['color.red'])

    def test_resolve_icons(self):
        with tempfile.TemporaryDirectory() as dark:
            open(f'{dark}/refresh.svg', 'w').close()
            open(f'{dark}/update.svg', 'w').close()
            qss = 'a{x:url("@icons_dir/refresh.svg")} b{x:url("@icons_dir/upgrade.svg")} c{x:url("@icons_dir/exclamation.svg")}'

            res = resolve_icons(qss, dark=True, light_dir='/light', dark_dir=dark)
            self.assertIn(f'{dark}/refresh.svg', res)
            self.assertIn(f'{dark}/update.svg', res)  # alias
            self.assertIn('/light/exclamation.svg', res)  # missing in the dark set

            self.assertNotIn(dark, resolve_icons(qss, dark=False, light_dir='/light', dark_dir=dark))


class TintedIconsTest(TestCase):

    def test_resolve_icons__paints_icons_on_light_backgrounds_dark(self):
        with tempfile.TemporaryDirectory() as d:
            light, tinted = f'{d}/light', f'{d}/tinted'
            os.makedirs(light)

            with open(f'{light}/update.svg', 'w') as f:
                f.write('<path style="fill:#ffffff"/>')

            qss = 'a{x:url("@icons_dir/update.svg")}'

            res = resolve_icons(qss, dark=True, light_dir=light, dark_dir=d,
                                theme_vars={'upgrade.color': '#a3be8c'}, tinted_dir=tinted)
            self.assertIn(f'{tinted}/000000_update.svg', res)

            with open(f'{tinted}/000000_update.svg') as f:
                self.assertEqual('<path style="fill:#000000"/>', f.read())

    def test_resolve_icons__keeps_white_icons_on_dark_backgrounds(self):
        res = resolve_icons('a{x:url("@icons_dir/update.svg")}', dark=True, light_dir='/light', dark_dir='/dark',
                            theme_vars={'upgrade.color': '#27ae60'}, tinted_dir='/tinted')
        self.assertIn('/light/update.svg', res)

    def test_readable_on(self):
        self.assertEqual((255, 255, 255), kde_colors.readable_on((30, 30, 30)))
        self.assertEqual((0, 0, 0), kde_colors.readable_on((163, 190, 140)))
        self.assertEqual((1, 2, 3), kde_colors.readable_on((255, 255, 255), preferred=(1, 2, 3)))


class SessionTest(TestCase):

    @patch.dict(os.environ, {'XDG_CURRENT_DESKTOP': 'KDE', 'XDG_SESSION_DESKTOP': ''}, clear=True)
    def test_is_plasma_session(self):
        self.assertTrue(kde_colors.is_plasma_session())

    @patch.dict(os.environ, {'XDG_CURRENT_DESKTOP': 'GNOME', 'XDG_SESSION_DESKTOP': 'gnome'}, clear=True)
    def test_is_plasma_session__gnome(self):
        self.assertFalse(kde_colors.is_plasma_session())
