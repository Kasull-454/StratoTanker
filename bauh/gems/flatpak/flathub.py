"""
Flathub's API v2 (the v1 one, '/api/v1/apps/<id>', is gone: 404). read_app returns an app's data with the field
names of the v1 API, the ones the Flatpak gem reads (name, summary, iconDesktopUrl, currentReleaseVersion...).
"""
from datetime import datetime, timezone
from typing import Optional, List

from bauh.gems.flatpak.constants import FLATHUB_URL

APPSTREAM_URL = FLATHUB_URL + '/api/v2/appstream/{}'
V1_DATE_FORMAT = '%Y-%m-%dT%H:%M:%S.000Z'
SCREENSHOT_WIDTH = 1248  # the size closest to it is chosen (Flathub has 624, 752, 1248, the original...): sharp when large


def _date(timestamp) -> Optional[str]:
    try:
        return datetime.fromtimestamp(int(timestamp), tz=timezone.utc).strftime(V1_DATE_FORMAT)
    except (TypeError, ValueError, OverflowError):
        return None


def screenshot_urls(data: dict, width: int = SCREENSHOT_WIDTH) -> List[str]:
    urls = []

    for shot in data.get('screenshots') or ():
        sizes = [s for s in (shot.get('sizes') or ()) if s.get('src')]

        if sizes:
            def distance(size: dict) -> int:
                try:
                    return abs(int(size.get('width')) - width)
                except (TypeError, ValueError):
                    return 10 ** 6  # the original, without a size

            urls.append(min(sizes, key=distance)['src'])

    return urls


def to_v1(data: dict) -> dict:
    """ the fields of the v1 API from the v2 'appstream' data """
    urls = data.get('urls') or {}
    release = (data.get('releases') or [{}])[0] or {}
    v1 = {'flatpakAppId': data.get('id'),
          'name': data.get('name'),
          'summary': data.get('summary'),
          'description': data.get('description'),
          'developerName': data.get('developer_name'),
          'projectLicense': data.get('project_license'),
          'homepageUrl': urls.get('homepage'),
          'bugtrackerUrl': urls.get('bugtracker'),
          'helpUrl': urls.get('help'),
          'donationUrl': urls.get('donation'),
          'translateUrl': urls.get('translate'),
          'iconDesktopUrl': data.get('icon'),
          'iconMobileUrl': data.get('icon'),
          'currentReleaseVersion': release.get('version'),
          'currentReleaseDate': _date(release.get('timestamp')),
          'currentReleaseDescription': release.get('description'),
          'categories': [{'name': c} for c in data.get('categories') or () if c],
          'screenshots': [{'imgDesktopUrl': url} for url in screenshot_urls(data)]}
    return {k: v for k, v in v1.items() if v not in (None, '', [])}


def read_app(http_client, app_id: str) -> Optional[dict]:
    data = http_client.get_json(APPSTREAM_URL.format(app_id))
    return to_v1(data) if isinstance(data, dict) and data.get('id') else None
