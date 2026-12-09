import os

from bauh.commons import resource

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))

# the askpass helper used when no graphical one is installed: it hands sudo the password typed into bauh
ASKPASS_SCRIPT = f'{ROOT_DIR}/resources/askpass.sh'
ASKPASS_PASSWORD_VAR = 'BAUH_SCRAMJET_PASSWORD'


def get_icon_path() -> str:
    return resource.get_path('img/scramjet.svg', ROOT_DIR)
