import urllib.request, json, os, base64
from urllib.parse import urlencode
from pathlib import Path
token = os.environ.get('SONAR_TOKEN', '')
if not token:
    print('No SONAR_TOKEN')
    exit(0)
auth = 'Basic ' + base64.b64encode((token + ':').encode()).decode()
try:
    report_task = Path(os.environ['SONAR_REPORT_TASK'])
    properties = dict(line.split('=', 1) for line in report_task.read_text().splitlines() if '=' in line)
    task_id = properties.get('ceTaskId')
    if task_id:
        server_url = properties.get('serverUrl', 'https://sonarcloud.io').rstrip('/')
        task_url = f'{server_url}/api/ce/task?id={task_id}'
        req = urllib.request.Request(task_url, headers={'Authorization': auth})
        with urllib.request.urlopen(req) as r:
            task = json.loads(r.read().decode()).get('task', {})
            details = {key: task.get(key) for key in ('id', 'status', 'errorMessage', 'errorStacktrace') if task.get(key)}
            print('CE TASK DETAILS:\n', json.dumps(details, indent=2))
            if task.get('status') != 'SUCCESS' or not task.get('analysisId'):
                exit(0)
    else:
        print('No ceTaskId in Sonar report-task.txt')
        exit(0)
except Exception as e:
    print('ERR CE task:', e)
    exit(0)
try:
    req = urllib.request.Request('https://sonarcloud.io/api/qualitygates/project_status?' + urlencode({'analysisId': task['analysisId']}), headers={'Authorization': auth})
    with urllib.request.urlopen(req) as r:
        res = json.loads(r.read().decode())
        print('QUALITY GATE STATUS:\n', json.dumps(res, indent=2))
except Exception as e:
    print('ERR status:', e)
ref_name = os.environ['GITHUB_REF_NAME']
scope = (
    {'pullRequest': ref_name.split('/')[0]}
    if os.environ['GITHUB_EVENT_NAME'] == 'pull_request'
    else {'branch': ref_name}
)
try:
    params = urlencode({'componentKeys': 'tundzai001_Connect2', 'resolved': 'false', 'ps': 100, **scope})
    req2 = urllib.request.Request(f'https://sonarcloud.io/api/issues/search?{params}', headers={'Authorization': auth})
    with urllib.request.urlopen(req2) as r:
        res2 = json.loads(r.read().decode())
        print('OPEN ISSUES:\n', json.dumps(res2.get('issues', []), indent=2))
except Exception as e:
    print('ERR issues:', e)
try:
    params = urlencode({'component': 'tundzai001_Connect2', **scope, 'metricKeys': 'coverage,new_coverage,new_lines_to_cover,new_uncovered_lines'})
    req3 = urllib.request.Request(f'https://sonarcloud.io/api/measures/component?{params}', headers={'Authorization': auth})
    with urllib.request.urlopen(req3) as r:
        measures = json.loads(r.read().decode()).get('component', {}).get('measures', [])
        print('COVERAGE TOTAL:\n', json.dumps(measures, indent=2))
except Exception as e:
    print('ERR coverage total:', e)
try:
    params = urlencode({'component': 'tundzai001_Connect2', **scope, 'metricKeys': 'new_coverage,new_lines_to_cover,new_uncovered_lines', 'qualifiers': 'FIL', 'strategy': 'leaves', 'ps': '500'})
    req4 = urllib.request.Request(f'https://sonarcloud.io/api/measures/component_tree?{params}', headers={'Authorization': auth})
    with urllib.request.urlopen(req4) as r:
        tree = json.loads(r.read().decode()).get('components', [])
        coverage_files = []
        for component in tree:
            measures = {}
            for measure in component.get('measures', []):
                value = measure.get('value')
                if value is None:
                    value = next((period.get('value') for period in measure.get('periods', []) if period.get('index') == 1), None)
                measures[measure['metric']] = value
            if int(measures.get('new_lines_to_cover') or 0) > 0:
                coverage_files.append({'path': component.get('path'), **measures})
        print(f'NEW CODE COVERAGE BY FILES ({len(tree)} components):\n', json.dumps(coverage_files, indent=2))
except Exception as e:
    print('ERR coverage details:', e)
