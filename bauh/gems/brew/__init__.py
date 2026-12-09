import os

from bauh.commons import resource

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))


def get_icon_path() -> str:
    return resource.get_path('img/brew.svg', ROOT_DIR)
