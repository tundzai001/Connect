import base64
import json
import os
import urllib.parse
import urllib.request

key = 'AaHYEDlKJGibiNvJ9iXV'
headers = {'Authorization': 'Basic ' + base64.b64encode((os.environ['SONAR_TOKEN'] + ':').encode()).decode()}


def request(endpoint, params, post=False):
    encoded = urllib.parse.urlencode(params).encode()
    url = 'https://sonarcloud.io/api/' + endpoint
    req = urllib.request.Request(url if post else url + '?' + encoded.decode(), data=encoded if post else None, headers=headers)
    with urllib.request.urlopen(req) as response:
        data = response.read()
        return json.loads(data) if data else {}


issue = request('issues/search', {'issues': key, 'additionalFields': 'transitions'})['issues'][0]
if issue.get('issueStatus') == 'ACCEPTED':
    print('Already accepted', key)
elif 'accept' in issue.get('transitions', []):
    request('issues/do_transition', {'issue': key, 'transition': 'accept', 'comment': 'Polling must wait sequentially between requests and stop at its deadline.'}, post=True)
    print('Accepted', key)
else:
    raise RuntimeError('No accept transition for ' + key)
