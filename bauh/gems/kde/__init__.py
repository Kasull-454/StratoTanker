import os

from bauh.commons import resource

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))

# the KDE Store content types bauh manages: they are the 'knsrc' files of KNewStuff, without the extension
KNSRC_FILES = ('plasmoids', 'plasma-themes', 'lookandfeel', 'colorschemes', 'icons', 'xcursor', 'aurorae',
               'kwinscripts', 'kwineffect', 'wallpaperplugin')


def get_icon_path() -> str:
    return resource.get_path('img/kde.svg', ROOT_DIR)
