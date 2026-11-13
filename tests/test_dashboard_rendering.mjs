import assert from 'node:assert/strict';
import test from 'node:test';
import {state} from '../aitogy.click/frontend/js/dashboard/state.js';

function documentWith(ids) {
    const elements = new Map(ids.map(id => [id, {innerHTML: '', textContent: '', hidden: false, value: '', style: {}, classList: {toggle() {}}}]));
    globalThis.document = {querySelector: selector => elements.get(selector.slice(1)) || null};
    return id => elements.get(id);
}

test('device list escapes names and distinguishes connected, offline and unprovisioned agents', async () => {
    const get = documentWith(['deviceList', 'pageSummary', 'pagination', 'metricTotal', 'metricOnline', 'metricMismatch']);
    const {renderDevices} = await import('../aitogy.click/frontend/js/dashboard/devices.js');
    state.page = 1;
    state.devices = [
        {id: 'active', name: '<script>', status: 'online', provisioned: true, is_synced: false, agent_version: '1', expected_agent_version: '2'},
        {id: 'offline', status: 'offline', provisioned: true},
        {id: 'new', status: 'offline', provisioned: false},
    ];
    renderDevices();
    const html = get('deviceList').innerHTML;
    assert.match(html, /&lt;script&gt;/);
    assert.doesNotMatch(html, /<script>/);
    assert.match(html, /Lệch phiên bản agent/);
    assert.match(html, /data-action="provision" data-device-id="new"/);
    assert.match(html, /data-action="shell" data-device-id="offline" disabled/);
    assert.equal(get('metricOnline').textContent, 1);
    assert.equal(get('metricMismatch').textContent, 1);
});

test('project workspace only offers editing actions to managers', async () => {
    const get = documentWith(['projectList', 'projectCount', 'projectListPanel', 'projectDetailPanel', 'userProjectSelect']);
    globalThis.location = {hash: '', pathname: '/management'};
    globalThis.window = {addEventListener() {}};
    const {renderAdminWorkspace} = await import('../aitogy.click/frontend/js/dashboard/admin.js');
    state.networks = [{id: 'a', name: '<Owner>', role: 'owner'}, {id: 'b', name: 'Read only', role: 'viewer'}];
    renderAdminWorkspace();
    const html = get('projectList').innerHTML;
    assert.match(html, /&lt;Owner&gt;/);
    assert.equal((html.match(/data-project-settings=/g) || []).length, 1);
    assert.equal(get('projectCount').textContent, '2 dự án');
    assert.equal(get('projectDetailPanel').hidden, true);
});
