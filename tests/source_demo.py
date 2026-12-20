"""A made-up source for the tests: a little music service with an account, at the address in its settings."""
import json, urllib.error, urllib.request
import sources

TITLE = 'Demo Music'
CAN = ('library', 'play', 'mix')
FIELDS = [('url', 'Address', False), ('user', 'User name', False), ('password', 'Password', True)]


def _get(st, sec, path):
    r = urllib.request.Request(st['url'] + path, headers={'Authorization': 'Bearer ' + sec['key']})
    try:
        return json.load(urllib.request.urlopen(r, timeout=5))
    except urllib.error.HTTPError as e:
        raise sources.SignIn if e.code == 401 else OSError


def connect(a):
    if a['password'] != 'right':
        raise ValueError('Wrong user name or password')
    return {'url': a['url']}, {'key': 'key-of-' + a['user']}


def check(st, sec):
    _get(st, sec, '/me')


def track(st, sec, group, item):
    return _get(st, sec, f'/track/{item}')


def stream(st, sec, group, item):
    d = _get(st, sec, f'/track/{item}')  # gone or not allowed: an error, and the song is skipped
    return st['url'] + d['file'] + '?ticket=once', {'Authorization': 'Bearer ' + sec['key']}
