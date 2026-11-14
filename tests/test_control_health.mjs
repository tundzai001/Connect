import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import test from 'node:test';

const source = (await readFile(new URL('../aitogy.click/frontend/js/dashboard/main.js', import.meta.url), 'utf8'))
    .replace(/^import .*;\r?\n/gm, '').replace(/^try \{ await bootDashboard\(\); \} catch \(error\) \{ handleBootError\(error\); \}$/m, '');
const nodes = new Map();
globalThis.healthHarness = {
    $: (selector) => {
        if (!nodes.has(selector)) nodes.set(selector, {textContent: '', className: '', closest: () => null});
        return nodes.get(selector);
    },
};
const {renderControlHealth} = await import(`data:text/javascript;base64,${Buffer.from(`const {$} = globalThis.healthHarness;\n${source}\nexport {renderControlHealth};`).toString('base64')}`);

test('control health distinguishes connected, disconnected and unavailable', () => {
    for (const [health, available, expected, metric, operation] of [
        [{mqtt: true}, true, 'MQTT đã kết nối', 'Sẵn sàng', 'Hệ thống điều khiển sẵn sàng'],
        [{mqtt: false}, true, 'MQTT mất kết nối', 'Mất kết nối', 'MQTT mất kết nối'],
        [null, false, 'Không kiểm tra được MQTT', 'Không rõ', 'Không kiểm tra được health'],
    ]) {
        renderControlHealth(health, available);
        assert.equal(nodes.get('#controlStatus').textContent, expected);
        assert.equal(nodes.get('#metricControl').textContent, metric);
        assert.equal(nodes.get('#managementOperation').textContent, operation);
    }
});
