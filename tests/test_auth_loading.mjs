import assert from 'node:assert/strict';
import test from 'node:test';

test('authentication status is inserted before the dashboard loads', async () => {
    let inserted;
    globalThis.document = {
        createElement: (tag) => ({tag}),
        currentScript: {before: (element) => { inserted = element; }},
    };
    try {
        await import('../aitogy.click/frontend/js/dashboard/auth-loading.js');
        assert.equal(inserted.tag, 'output');
        assert.equal(inserted.id, 'auth-loading');
        assert.match(inserted.textContent, /kiểm tra phiên đăng nhập/);
    } finally {
        delete globalThis.document;
    }
});
