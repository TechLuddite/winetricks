# Homepage: https://github.com/josephbisch/test-releases-api/blob/master/github-api-releases.py
#
# Copyright:
#   Copyright (C) 2016 Joseph Bisch <joseph.bisch AT gmail.com>
#
# License:
#   This program is free software; you can redistribute it and/or
#   modify it under the terms of the GNU Lesser General Public
#   License as published by the Free Software Foundation; either
#   version 2.1 of the License, or (at your option) any later
#   version.
#
#   This program is distributed in the hope that it will be useful,
#   but WITHOUT ANY WARRANTY; without even the implied warranty of
#   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#   GNU Lesser General Public License for more details.
#
#   You should have received a copy of the GNU Lesser General Public
#   License along with this program.  If not, see
#   <https://www.gnu.org/licenses/>.

import ntpath
import os
import sys
import time
from urllib.parse import urljoin

import magic
import requests

GITHUB_API = 'https://api.github.com'
REQUEST_TIMEOUT = 30
RELEASE_LOOKUP_ATTEMPTS = 3


def check_status(res, expected_status):
    if res.status_code == expected_status:
        return True

    try:
        body = res.json()
    except ValueError:
        body = None
    message = body.get('message') if isinstance(body, dict) else None
    detail = ': %s' % message if message else ''
    print('ERROR: HTTP %s%s' % (res.status_code, detail), file=sys.stderr)
    return False


def create_release(url, tag, headers):
    data = {'tag_name': tag, 'name': tag, 'body': 'winetricks - %s' % tag}
    res = requests.post(url, json=data, headers=headers, timeout=REQUEST_TIMEOUT)
    return check_status(res, 201)


def upload_asset(path, owner, repo, tag):
    token = os.environ.get('GITHUB_TOKEN')
    if not token:
        print('ERROR: GITHUB_TOKEN is required', file=sys.stderr)
        return 1
    headers = {'Authorization': 'Bearer %s' % token}
    releases_url = urljoin(GITHUB_API, '/'.join(['repos', owner, repo, 'releases']))
    lookup_url = '/'.join([releases_url, 'tags', tag])

    # Create at most once. Retry only while the new release is still missing.
    for attempt in range(RELEASE_LOOKUP_ATTEMPTS):
        res = requests.get(lookup_url, headers=headers, timeout=REQUEST_TIMEOUT)
        if res.status_code != 404:
            break
        if attempt == 0 and not create_release(releases_url, tag, headers):
            return 1
        if attempt < RELEASE_LOOKUP_ATTEMPTS - 1:
            time.sleep(1)
    if not check_status(res, 200):
        return 1

    try:
        body = res.json()
    except ValueError as exc:
        raise ValueError('Release response contains invalid JSON') from exc
    upload_url = body.get('upload_url') if isinstance(body, dict) else None
    upload_url = upload_url.partition('{')[0] if isinstance(upload_url, str) else ''
    if not upload_url:
        print('ERROR: Release response has no upload_url', file=sys.stderr)
        return 1

    fname = ntpath.basename(path)
    with open(path, 'rb') as f:
        contents = f.read()

    if hasattr(magic, 'from_file'):
        content_type = magic.from_file(path, mime=True)
    else:
        content_type = magic.detect_from_filename(path).mime_type

    headers['Content-Type'] = content_type
    params = {'name': fname}

    res = requests.post(upload_url, data=contents, headers=headers, params=params,
                        timeout=REQUEST_TIMEOUT)

    if not check_status(res, 201):
        return 1
    print('SUCCESS: %s uploaded' % fname)
    return 0


def main():
    if len(sys.argv) < 5:
        print('Usage: %s PATH OWNER REPO TAG' % sys.argv[0], file=sys.stderr)
        return 1
    path, owner, repo, tag = sys.argv[1:5]
    if not os.path.isabs(path):
        path = os.path.join(os.path.dirname(os.path.realpath(__file__)), path)
    try:
        return upload_asset(path, owner, repo, tag)
    except (OSError, ValueError) as exc:
        print('ERROR: %s' % exc, file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main())
