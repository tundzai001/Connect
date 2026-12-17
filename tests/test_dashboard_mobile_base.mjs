import assert from 'node:assert/strict';
import test from 'node:test';
import { backend } from '../aitogy.click/frontend/js/api.js';
import { bindMobileBase, cleanVersion } from '../aitogy.click/frontend/js/dashboard/mobile-base.js';

class Element {
    constructor() { this.listeners = {}; this.classList = {toggle() {}}; this.dataset = {}; this.value = ''; this.textContent = ''; this.hidden = false; }
    addEventListener(type, handler) { this.listeners[type] = handler; }
    dispatch(type, event = {}) { return this.listeners[type]?.({preventDefault() {}, target: this, ...event}); }
    setAttribute(name, value) { this[name] = value; }
    replaceChildren(...children) { this.children = children; }
    append(...children) { this.children = children; }
}

function setup(supported = true) {
    const elements = new Map();
    const get = id => { if (!elements.has(id)) elements.set(id, new Element()); return elements.get(id); };
    let finishRead;
    const sent = [];
    const serial = {
        addEventListener(type, callback) { this[type] = callback; },
        async requestPort() { return port; },
    };
    const port = {
        getInfo: () => ({usbVendorId: 0x1234, usbProductId: 0xabcd}),
        async open(options) { this.opened = options; this.readable = {getReader: () => ({read: () => new Promise(resolve => { finishRead = resolve; }), cancel: async () => finishRead({done: true}), releaseLock() {}})}; this.writable = {getWriter: () => ({write: async data => sent.push(new TextDecoder().decode(data)), releaseLock() {}})}; },
        async setSignals(signals) { this.signals = signals; },
        async close() { this.readable = this.writable = null; },
    };
    globalThis.document = {getElementById: get, createElement: () => new Element()};
    Object.defineProperty(globalThis, 'navigator', {value: supported ? {serial} : {}, configurable: true});
    globalThis.window = {isSecureContext: true, addEventListener() {}};
    get('baseBaud').value = '115200';
    bindMobileBase();
    return {get, port, sent, serial};
}

function validFiles() {
    const entries = [[1,2,0x9000,0x5000],[1,0,0xe000,0x2000],[0,16,0x10000,0x140000],[0,17,0x150000,0x140000],[1,130,0x290000,0x140000],[1,2,0x3d0000,0x20000],[1,3,0x3f0000,0x10000]];
    const image = new Uint8Array(32); image[0] = 0xe9;
    const table = new Uint8Array(0xc00).fill(0xff); const view = new DataView(table.buffer);
    entries.forEach(([type, subtype, offset, size], index) => { const pos = index * 32; view.setUint16(pos, 0x50aa, true); table[pos+2] = type; table[pos+3] = subtype; view.setUint32(pos+4, offset, true); view.setUint32(pos+8, size, true); });
    return [['bootloader.bin', image], ['partitions.bin', table], ['firmware.bin', image]].map(([name, data]) => ({name, size: data.length, arrayBuffer: async () => data.buffer}));
}

test('USB serial connection, commands, baud changes and disconnect', async () => {
    const {get, port, sent} = setup();
    assert.equal(get('baseConnect').disabled, false);
    assert.equal(get('baseSend').disabled, true);
    await get('baseConnect').dispatch('click');
    assert.deepEqual(port.opened, {baudRate: 115200});
    assert.deepEqual(port.signals, {dataTerminalReady: false, requestToSend: false});
    assert.equal(get('basePortName').textContent, 'USB 1234:abcd');
    assert.equal(get('baseSend').disabled, false);
    get('baseCommand').value = '  ATG  ';
    await get('baseCommandForm').dispatch('submit');
    assert.deepEqual(sent, ['ATG\r\n']);
    assert.equal(get('baseCommand').value, '');
    get('baseBaud').value = '9600';
    await get('baseBaud').dispatch('change');
    assert.deepEqual(port.opened, {baudRate: 9600});
    await get('baseDisconnect').dispatch('click');
    assert.equal(get('baseSend').disabled, true);
    assert.equal(get('baseConnect').disabled, false);
});

test('firmware selection requires all valid images before enabling flash', async () => {
    const {get} = setup();
    await get('baseConnect').dispatch('click');
    await get('baseFiles').dispatch('change', {target: {files: []}});
    assert.match(get('baseError').textContent, /Còn thiếu/);
    assert.equal(get('baseFlash').disabled, true);
    await get('baseFiles').dispatch('change', {target: {files: validFiles()}});
    assert.equal(get('baseError').hidden, true);
    assert.equal(get('baseFlash').disabled, false);
    assert.match(get('baseFlashStatus').textContent, /hợp lệ/);
    await get('baseDisconnect').dispatch('click');
    assert.equal(get('baseFlash').disabled, true);
});

test('unsupported browser disables connection and explains why', () => {
    const {get} = setup(false);
    assert.equal(get('baseConnect').disabled, true);
    assert.match(get('baseSupport').textContent, /Chrome hoặc Edge/);
});

test('mobile base page exposes serial and firmware controls in a safe initial state', async () => {
    globalThis.React = {createElement: (type, props, ...children) => ({type, props: props || {}, children})};
    const {MobileBasePage} = await import('../aitogy.click/frontend/js/dashboard/mobile-base-view.js');
    const nodes = [];
    const visit = node => { if (!node || typeof node !== 'object') return; nodes.push(node); node.children.forEach(visit); };
    visit(MobileBasePage());
    const byId = id => nodes.find(node => node.props.id === id);
    assert.equal(byId('baseFiles').props.multiple, true);
    assert.equal(byId('baseFiles').props.accept, '.bin');
    for (const id of ['baseFlash', 'baseDisconnect', 'baseCommand', 'baseSend']) assert.equal(byId(id).props.disabled, true);
    assert.equal(byId('baseError').props.role, 'alert');
    assert.equal(byId('baseFlashStatus').props.role, 'status');
    assert.equal(byId('baseProgress').props.value, 0);
    assert.equal(byId('baseBaud').props.defaultValue, '115200');
});

test('firmware selection rejects oversized images and accepts drop', async () => {
    const {get} = setup();
    const files = validFiles();
    files[0].size = 0x7001;
    await get('baseFiles').dispatch('change', {target: {files}});
    assert.match(get('baseError').textContent, /vượt dung lượng/);
    files[0].size = 32;
    get('baseDrop').dispatch('drop', {dataTransfer: {files}});
    await new Promise(setImmediate);
    assert.match(get('baseFlashStatus').textContent, /hợp lệ/);
});

test('USB errors are reported and cancelled port selection stays silent', async () => {
    const {get, serial} = setup();
    serial.requestPort = async () => { throw Object.assign(new Error('cancelled'), {name: 'NotFoundError'}); };
    await get('baseConnect').dispatch('click');
    assert.equal(get('baseError').hidden, true);
    serial.requestPort = async () => { throw new Error('port busy'); };
    await get('baseConnect').dispatch('click');
    assert.match(get('baseError').textContent, /port busy/);
    assert.equal(get('baseConnect').disabled, false);
    get('baseClearLog').dispatch('click');
    assert.equal(get('baseTerminal').textContent, '');
});

test('flash writes validated images, reports progress and resumes serial monitoring', async () => {
    const {ESPLoader, Transport} = await import('../aitogy.click/frontend/js/vendor/esptool-js-0.7.1.js');
    const saved = {main: ESPLoader.prototype.main, writeFlash: ESPLoader.prototype.writeFlash, after: ESPLoader.prototype.after, disconnect: Transport.prototype.disconnect};
    let written, reset;
    ESPLoader.prototype.main = async function () { this.chip = {CHIP_NAME: 'ESP32'}; return 'ESP32'; };
    ESPLoader.prototype.writeFlash = async options => { written = options; options.reportProgress(0, 32, 32); };
    ESPLoader.prototype.after = async mode => { reset = mode; };
    Transport.prototype.disconnect = async () => {};
    try {
        const {get} = setup();
        await get('baseConnect').dispatch('click');
        await get('baseFiles').dispatch('change', {target: {files: validFiles()}});
        await get('baseFlash').dispatch('click');
        assert.deepEqual(written.fileArray.map(image => image.address), [0x1000, 0x8000, 0xe000, 0x10000]);
        assert.equal(written.eraseAll, false);
        assert.equal(reset, 'hard_reset');
        assert.equal(get('basePercent').textContent, '100%');
        assert.match(get('baseFlashStatus').textContent, /Theo dõi log/);
        assert.equal(get('baseSend').disabled, false);
        await get('baseDisconnect').dispatch('click');
    } finally {
        Object.assign(ESPLoader.prototype, {main: saved.main, writeFlash: saved.writeFlash, after: saved.after});
        Transport.prototype.disconnect = saved.disconnect;
    }
});

test('flash refuses the wrong chip without writing', async () => {
    const {ESPLoader, Transport} = await import('../aitogy.click/frontend/js/vendor/esptool-js-0.7.1.js');
    const main = ESPLoader.prototype.main, write = ESPLoader.prototype.writeFlash, disconnect = Transport.prototype.disconnect;
    let wrote = false;
    ESPLoader.prototype.main = async function () { this.chip = {CHIP_NAME: 'ESP32-S3'}; return 'ESP32-S3'; };
    ESPLoader.prototype.writeFlash = async () => { wrote = true; };
    Transport.prototype.disconnect = async () => {};
    try {
        const {get} = setup();
        await get('baseConnect').dispatch('click');
        await get('baseFiles').dispatch('change', {target: {files: validFiles()}});
        await get('baseFlash').dispatch('click');
        assert.equal(wrote, false);
        assert.match(get('baseError').textContent, /không khớp/);
        assert.match(get('baseFlashStatus').textContent, /Nạp chưa hoàn tất/);
        await get('baseDisconnect').dispatch('click');
    } finally {
        ESPLoader.prototype.main = main;
        ESPLoader.prototype.writeFlash = write;
        Transport.prototype.disconnect = disconnect;
    }
});

test('flash reports reset failure after a successful write', async () => {
    const {ESPLoader, Transport} = await import('../aitogy.click/frontend/js/vendor/esptool-js-0.7.1.js');
    const saved = {main: ESPLoader.prototype.main, writeFlash: ESPLoader.prototype.writeFlash, after: ESPLoader.prototype.after, disconnect: Transport.prototype.disconnect};
    ESPLoader.prototype.main = async function () { this.chip = {CHIP_NAME: 'ESP32'}; return 'ESP32'; };
    ESPLoader.prototype.writeFlash = async () => {};
    ESPLoader.prototype.after = async () => { throw new Error('reset failed'); };
    Transport.prototype.disconnect = async () => {};
    try {
        const {get} = setup();
        await get('baseConnect').dispatch('click');
        await get('baseFiles').dispatch('change', {target: {files: validFiles()}});
        await get('baseFlash').dispatch('click');
        assert.match(get('baseError').textContent, /Đã ghi firmware, nhưng chưa khởi động lại được/);
        assert.match(get('baseError').textContent, /reset failed/);
        assert.match(get('baseFlashStatus').textContent, /Nhấn RESET/);
        assert.equal(get('baseSend').disabled, false);
        await get('baseDisconnect').dispatch('click');
    } finally {
        Object.assign(ESPLoader.prototype, {main: saved.main, writeFlash: saved.writeFlash, after: saved.after});
        Transport.prototype.disconnect = saved.disconnect;
    }
});

test('unplugging the active USB port disables serial commands', async () => {
    const {get, port, serial} = setup();
    await get('baseConnect').dispatch('click');
    serial.disconnect({target: {}});
    assert.equal(get('baseSend').disabled, false);
    serial.disconnect({target: port});
    assert.equal(get('baseSend').disabled, true);
    assert.match(get('baseTerminal').textContent, /Cáp USB đã bị ngắt/);
    await get('baseDisconnect').dispatch('click');
});

test('cleanVersion trims and normalizes version prefixes', () => {
    assert.equal(cleanVersion('V3.0.2'), '3.0.2');
    assert.equal(cleanVersion('v1.0.0'), '1.0.0');
    assert.equal(cleanVersion('  3.0.2-beta  '), '3.0.2-BETA');
    assert.equal(cleanVersion(''), '');
    assert.equal(cleanVersion(null), '');
});

test('server firmware populates all three rows and waits for a USB connection', async () => {
    const files = validFiles();
    const originalLatest = backend.firmwareLatest;
    const originalFetch = globalThis.fetch;
    backend.firmwareLatest = async () => ({
        version: 'v1.1.1',
        files: Object.fromEntries(files.map(file => [file.name, {size: file.size}])),
        download_urls: Object.fromEntries(files.map(file => [file.name, `/api/firmware/download/${file.name}`])),
    });
    globalThis.fetch = async url => ({ok: true, arrayBuffer: files.find(file => url.endsWith(file.name)).arrayBuffer});
    const {get} = setup();
    try {
        await get('btnFetchServerFirmware').dispatch('click');
        assert.deepEqual(get('baseFileList').children.map(row => row.children[1].textContent), files.map(file => file.name));
        assert.ok(get('baseFileList').children.every(row => row.children[2].textContent.includes('Đã tải từ máy chủ')));
        assert.match(get('baseFlashStatus').textContent, /v1\.1\.1.*Kết nối ESP32 qua USB/);
        assert.equal(get('baseFlash').disabled, true);
        await get('baseConnect').dispatch('click');
        assert.equal(get('baseFlash').disabled, false);
        assert.match(get('baseFlashStatus').textContent, /Sẵn sàng nạp/);

        globalThis.fetch = async () => ({ok: false, status: 404});
        await get('btnFetchServerFirmware').dispatch('click');
        assert.equal(get('baseFlash').disabled, true);
        assert.ok(get('baseFileList').children.every(row => row.children[2].textContent === 'Chưa có tệp'));
        assert.match(get('baseError').textContent, /HTTP 404/);
        await get('baseDisconnect').dispatch('click');
    } finally {
        backend.firmwareLatest = originalLatest;
        globalThis.fetch = originalFetch;
    }
});
