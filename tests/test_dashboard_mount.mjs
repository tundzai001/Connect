import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import test from 'node:test';

async function viewSource() {
    const source = await readFile(new URL('../aitogy.click/frontend/js/dashboard/view.js', import.meta.url), 'utf8');
    const mobileBase = await readFile(new URL('../aitogy.click/frontend/js/dashboard/mobile-base-view.js', import.meta.url), 'utf8');
    return source.replace('./mobile-base-view.js', `data:text/javascript;base64,${Buffer.from(mobileBase).toString('base64')}`);
}

test('dashboard readiness waits for the React commit before form handlers bind', async () => {
    const source = await viewSource();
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

test('/dashboard renders overview view and /devices renders devices view with distinct visibility', async () => {
    const source = await viewSource();
    let shellNode;
    globalThis.React = {
        createElement: (type, props, ...children) => ({type, props, children}),
        useLayoutEffect: (effect) => { effect(); },
    };
    globalThis.document = {getElementById: () => ({id: 'app-root'})};
    globalThis.window = {
        ReactDOM: {
            createRoot: () => ({
                render: (el) => { shellNode = el.type(el.props); },
            }),
        },
    };

    // Test /dashboard
    globalThis.location = {pathname: '/dashboard'};
    try {
        const {mountDashboard: mountDashboardView} = await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}#dash`);
        await mountDashboardView();
        const main = shellNode.children.find((c) => c && c.props && c.props.className && c.props.className.includes('dashboard-main'));
        assert.ok(main, 'main container found');
        const overviewComponent = main.children[0];
        const devicesComponent = main.children[1];
        const ovDOM = overviewComponent.type(overviewComponent.props);
        const devDOM = devicesComponent.type(devicesComponent.props);
        assert.equal(ovDOM.props['data-view-panel'], 'overview');
        assert.equal(overviewComponent.props.hidden, false, '/dashboard overview should NOT be hidden');
        assert.equal(devDOM.props['data-view-panel'], 'devices');
        assert.equal(devicesComponent.props.hidden, true, '/dashboard devices should be hidden');

        // Test /devices
        globalThis.location = {pathname: '/devices'};
        const {mountDashboard: mountDevicesView} = await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}#dev`);
        await mountDevicesView();
        const devMain = shellNode.children.find((c) => c && c.props && c.props.className && c.props.className.includes('dashboard-main'));
        const ovComp = devMain.children[0];
        const devComp = devMain.children[1];
        const ovCompDOM = ovComp.type(ovComp.props);
        const devCompDOM = devComp.type(devComp.props);
        assert.equal(ovCompDOM.props['data-view-panel'], 'overview');
        assert.equal(ovComp.props.hidden, true, '/devices overview should be hidden');
        assert.equal(devCompDOM.props['data-view-panel'], 'devices');
        assert.equal(devComp.props.hidden, false, '/devices devices should NOT be hidden');

        // Verify header nav buttons reflect route
        const headerComponent = shellNode.children.find((c) => c && c.type && typeof c.type === 'function' && c.type.name === 'Header');
        if (headerComponent) {
            const headerDOM = headerComponent.type(headerComponent.props);
            const container = headerDOM.children.find((c) => c && c.props && c.props.className && c.props.className.includes('header-main'));
            const nav = container.children.find((c) => c && c.props && c.props.className && c.props.className.includes('dashboard-nav'));
            assert.ok(nav, 'dashboard nav found in header');
            const [dashBtn, devBtn, baseBtn, mgmtBtn] = nav.children;
            assert.equal(dashBtn.props.className.includes('is-active'), false, 'dashboard btn should not be active on /devices');
            assert.equal(devBtn.props.className.includes('is-active'), true, 'devices btn should be active on /devices');
            assert.equal(mgmtBtn.props.className.includes('is-active'), false, 'mgmt btn should not be active on /devices');
            assert.equal(dashBtn.props['data-nav-href'], '/dashboard');
            assert.equal(devBtn.props['data-nav-href'], '/devices');
            assert.equal(mgmtBtn.props['data-nav-href'], '/management');
            assert.equal(baseBtn.props['data-nav-href'], '/mobile-base');
            assert.equal(baseBtn.props['aria-label'], 'Base di động');
        }
        globalThis.location = {pathname: '/mobile-base'};
        await mountDevicesView();
        const baseMain = shellNode.children.find((c) => c?.props?.className?.includes('dashboard-main'));
        assert.equal(baseMain.children[0].type.name, 'MobileBasePage');
        assert.equal(baseMain.children[1], null, 'mobile base does not mount the Linux device table');
    } finally {
        for (const key of ['React', 'location', 'document', 'window']) delete globalThis[key];
    }
});
