import os
import sys
from logging import Logger
from typing import Tuple, Optional

from PyQt6.QtCore import QCoreApplication
from PyQt6.QtGui import QPalette
from PyQt6.QtWidgets import QApplication

from bauh import __app_name__, __version__
from bauh.api.paths import CACHE_DIR
from bauh.stylesheet import process_theme, read_default_themes, read_user_themes, read_theme_metada
from bauh.view.util import util, translation, resource
from bauh.view.util import kde_colors
from bauh.view.util.translation import I18n

DEFAULT_I18N_KEY = 'en'
PROPERTY_HARDCODED_STYLESHEET = 'hcqss'

# palette defined before applying a theme: restored when leaving the 'plasma' theme (that replaces it)
_base_palette: Optional[QPalette] = None
_color_scheme_watcher = None  # bauh.view.qt.kde_palette.ColorSchemeWatcher


def new_qt_application(app_config: dict, logger: Logger, quit_on_last_closed: bool = False, name: str = None) -> QApplication:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(quit_on_last_closed)  # otherwise windows opened through the tray icon kill the application when closed
    app.setApplicationName(name if name else __app_name__)
    app.setApplicationVersion(__version__)
    # the .desktop file bauh was started from (Wayland app id): KWin needs it to give the window the focus with the
    # activation token the launcher passes ('StartupNotify=true')
    app.setDesktopFileName(os.getenv('BAUH_DESKTOP_ENTRY') or __app_name__)
    app.setWindowIcon(util.get_default_icon()[1])

    if app_config['ui']['qt_style']:
        app.setStyle(str(app_config['ui']['qt_style']))
    else:
        app.setStyle('fusion')

    app.setProperty('qt_style', app.style().objectName().lower())

    if not app_config['ui']['system_theme']:
        app.setPalette(app.style().standardPalette())

    global _base_palette
    _base_palette = QPalette(app.palette())

    theme_key = app_config['ui']['theme'].strip() if app_config['ui']['theme'] else None
    set_theme(theme_key=theme_key, app=app, logger=logger)

    return app


def _gen_i18n_data(app_config: dict, locale_dir: str) -> Tuple[str, dict, str, dict]:
    i18n_key, current_i18n = translation.get_locale_keys(app_config['locale'], locale_dir=locale_dir)
    default_i18n = translation.get_locale_keys(DEFAULT_I18N_KEY, locale_dir=locale_dir)[1] if i18n_key != DEFAULT_I18N_KEY else {}
    return i18n_key, current_i18n, DEFAULT_I18N_KEY, default_i18n


def generate_i18n(app_config: dict, locale_dir: str) -> I18n:
    return I18n(*_gen_i18n_data(app_config, locale_dir))


def _prepare_plasma_theme(theme_str: str, app: QApplication, logger: Logger) -> Tuple[str, dict]:
    """ applies the Plasma colors to the palette and returns the stylesheet / variables that follow them """
    from bauh.view.qt.kde_palette import build_palette, ColorSchemeWatcher

    scheme = kde_colors.ColorScheme.read()

    if scheme is None:
        logger.warning("No 'kdeglobals' file found: using the Breeze colors for the 'plasma' theme")
        scheme = kde_colors.ColorScheme({})

    app.setPalette(build_palette(scheme))

    global _color_scheme_watcher
    if _color_scheme_watcher is None:
        def _on_color_scheme_change():
            if app.property('theme_key') == kde_colors.THEME_KEY:
                logger.info('The Plasma color scheme has changed: reloading the theme')
                set_theme(theme_key=kde_colors.THEME_KEY, app=app, logger=logger)

        _color_scheme_watcher = ColorSchemeWatcher(_on_color_scheme_change, app)

    theme_vars = kde_colors.gen_theme_vars(scheme)
    theme_str = kde_colors.resolve_icons(theme_str=theme_str, dark=scheme.is_dark(),
                                         light_dir=resource.get_path('style/light/img'),
                                         dark_dir=resource.get_path('style/darcula/img'),
                                         theme_vars=theme_vars, tinted_dir=f'{CACHE_DIR}/themes/plasma')
    return theme_str, theme_vars


def _leave_plasma_theme(app: QApplication):
    global _color_scheme_watcher
    if _color_scheme_watcher is not None:
        _color_scheme_watcher.stop()
        _color_scheme_watcher.deleteLater()
        _color_scheme_watcher = None

        if _base_palette is not None:
            app.setPalette(_base_palette)


def set_theme(theme_key: str, app: QCoreApplication, logger: Logger):
    if theme_key != kde_colors.THEME_KEY:
        _leave_plasma_theme(app)

    if not theme_key:
        logger.warning("config: no theme defined")
    else:
        available_themes = {}
        default_themes = read_default_themes()
        available_themes.update(default_themes)

        theme_file = None

        if '/' in theme_key:
            if os.path.isfile(theme_key):
                user_sheets = read_user_themes()

                if user_sheets:
                    available_themes.update(user_sheets)

                    if theme_key in user_sheets:
                        theme_file = theme_key
        else:
            theme_file = default_themes.get(theme_key)

        if theme_file:
            with open(theme_file) as f:
                theme_str = f.read()

            if not theme_str:
                logger.warning("theme file '{}' has no content".format(theme_file))
            else:
                base_metadata = read_theme_metada(key=theme_key, file_path=theme_file)

                if base_metadata.abstract:
                    logger.warning("theme file '{}' is abstract (abstract = true) and cannot be loaded".format(theme_file))
                else:
                    extra_vars = None

                    if theme_key == kde_colors.THEME_KEY:
                        theme_str, extra_vars = _prepare_plasma_theme(theme_str, app, logger)

                    processed = process_theme(file_path=theme_file,
                                              metadata=base_metadata,
                                              theme_str=theme_str,
                                              available_themes=available_themes,
                                              extra_vars=extra_vars)

                    if processed:
                        app.setStyleSheet(processed[0])
                        app.setProperty('theme_key', theme_key)
                        logger.info("theme file '{}' loaded".format(theme_file))
                    else:
                        logger.warning("theme file '{}' could not be interpreted and processed".format(theme_file))
