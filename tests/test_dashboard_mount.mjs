import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import test from 'node:test';

test('dashboard readiness waits for the React commit before form handlers bind', async () => {
    const source = await readFile(new URL('../aitogy.click/frontend/js/dashboard/view.js', import.meta.url), 'utf8');
    let element;
    let afterCommit;
    let handlersBound = false;
    globalThis.React = {
        createElement: (type, props, ...children) => ({type, props, children}),
        useLayoutEffect: (effect) => { afterCommit = effect; },
    };
    globalThis.location = {pathname: '/dashboard'};
    globalThis.document = {getElementById: () => ({id: 'app-root'})};
    globalThis.window = {
        ReactDOM: {createRoot: () => ({render: (node) => { element = node; }})},
        // A frame may run before React commits its concurrent root.
        requestAnimationFrame: (callback) => queueMicrotask(callback),
    };
    try {
        const {mountDashboard} = await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`);
        const ready = mountDashboard().then(() => { handlersBound = true; });
        await new Promise(setImmediate);
        assert.equal(handlersBound, false, 'a frame is not proof that the forms exist');
        element.type(element.props);
        assert.equal(typeof afterCommit, 'function');
        afterCommit();
        await ready;
        assert.equal(handlersBound, true);
    } finally {
        for (const key of ['React', 'location', 'document', 'window']) delete globalThis[key];
    }
});
