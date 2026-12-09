import os

from bauh.commons import resource

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))

# the askpass helper used when no graphical one is installed: it hands sudo the password typed into bauh
ASKPASS_SCRIPT = f'{ROOT_DIR}/resources/askpass.sh'
ASKPASS_PASSWORD_VAR = 'BAUH_UJUST_PASSWORD'


def get_icon_path(name: str = 'ujust') -> str:
    return resource.get_path(f'img/{name}.svg', ROOT_DIR)
