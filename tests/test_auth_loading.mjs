import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import test from 'node:test';
import vm from 'node:vm';

test('authentication status is inserted before the dashboard loads', async () => {
    const source = await readFile(new URL('../aitogy.click/frontend/js/dashboard/auth-loading.js', import.meta.url), 'utf8');
    let inserted;
    const document = {
        createElement: (tag) => ({tag}),
        currentScript: {before: (element) => { inserted = element; }},
    };
    vm.runInNewContext(source, {document});
    assert.equal(inserted.tag, 'output');
    assert.equal(inserted.id, 'auth-loading');
    assert.match(inserted.textContent, /kiểm tra phiên đăng nhập/);
});
