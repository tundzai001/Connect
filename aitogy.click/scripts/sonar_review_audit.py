import base64
import json
import os
import urllib.parse
import urllib.request

headers = {'Authorization': 'Basic ' + base64.b64encode((os.environ['SONAR_TOKEN'] + ':').encode()).decode()}


def request(endpoint, params, post=False):
    encoded = urllib.parse.urlencode(params).encode()
    url = 'https://sonarcloud.io/api/' + endpoint
    req = urllib.request.Request(url if post else url + '?' + encoded.decode(), data=encoded if post else None, headers=headers)
    with urllib.request.urlopen(req) as response:
        data = response.read()
        return json.loads(data) if data else {}


complexity = {
    'AaHVdMGeZOqweJPoi9Nn', 'AaHVdMG4ZOqweJPoi9OL', 'AaHVdMEbZOqweJPoi9Lq',
    'AaHVdMEAZOqweJPoi9LU', 'AaHVdMH7ZOqweJPoi9PL', 'AaHVdMHlZOqweJPoi9O_',
}
keys = [
    'AaGk3F9dRvGsExkk6slY', 'AaGk3F9WRvGsExkk6slS', 'AaGk3F-SRvGsExkk6sl2', 'AaGk3F-SRvGsExkk6sl0', 'AaGk3F7dRvGsExkk6slN',
    'AaHVdMF4ZOqweJPoi9Na', 'AaHVdMF4ZOqweJPoi9Nb', 'AaHVdMF4ZOqweJPoi9Nc', 'AaHVdMFWZOqweJPoi9MA', 'AaHVdMFWZOqweJPoi9MB', 'AaHVdMFWZOqweJPoi9MC', 'AaHVdMFzZOqweJPoi9NZ', 'AaHVdMF9ZOqweJPoi9Nd', 'AaHVdMFWZOqweJPoi9L8', 'AaHVdMDfZOqweJPoi9LO', 'AaGk3F-SRvGsExkk6sl1', 'AaGk3F9DRvGsExkk6slO',
    'AaHVo9PfEEwCT0fbV5iu', 'AaHVo9PfEEwCT0fbV5it', 'AaHVo9RPEEwCT0fbV5iw', 'AaHVo9RPEEwCT0fbV5ix', 'AaHVdMGeZOqweJPoi9N6', 'AaHVdMGeZOqweJPoi9N8', 'AaHVdMGeZOqweJPoi9Nw', 'AaHVdMG4ZOqweJPoi9ON', 'AaHVdMG4ZOqweJPoi9OW', 'AaHVdMG4ZOqweJPoi9OV', 'AaHVdMG4ZOqweJPoi9OO', 'AaHVdMG4ZOqweJPoi9OQ', 'AaHVdMG4ZOqweJPoi9OS', 'AaHVdMG4ZOqweJPoi9Ob', 'AaHVdMG4ZOqweJPoi9Oc',
    'AaHVdMEqZOqweJPoi9Ly', 'AaHVdMFJZOqweJPoi9L3', 'AaHVdMHZZOqweJPoi9O7', 'AaHVdMGxZOqweJPoi9OG', 'AaHVdMGxZOqweJPoi9OH', 'AaHVdMGxZOqweJPoi9OI', *sorted(complexity),
]
for key in keys:
    found = request('issues/search', {'issues': key, 'additionalFields': 'transitions'}).get('issues', [])
    if not found:
        print('AUDIT ' + json.dumps({'key': key, 'missing': True}), flush=True)
        continue
    issue = found[0]
    if key in complexity and issue.get('status') not in ('OPEN', 'CONFIRMED', 'REOPENED'):
        if 'reopen' not in issue.get('transitions', []):
            raise RuntimeError('Cannot reopen complexity issue ' + key + ': ' + str(issue.get('transitions')))
        request('issues/do_transition', {'issue': key, 'transition': 'reopen', 'comment': 'Reopened for refactoring at the project owner’s request.'}, post=True)
        issue = request('issues/search', {'issues': key}).get('issues', [])[0]
    print('AUDIT ' + json.dumps({k: issue.get(k) for k in ('key', 'status', 'issueStatus', 'resolution', 'rule', 'component', 'message')}), flush=True)
