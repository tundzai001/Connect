import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
const source = await readFile(new URL('../aitogy.click/frontend/js/dashboard/firmware.js', import.meta.url), 'utf8');
const { images, validateImages } = await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`);

const entries = [[1, 2, 0x9000, 0x5000], [1, 0, 0xe000, 0x2000], [0, 16, 0x10000, 0x140000], [0, 17, 0x150000, 0x140000], [1, 130, 0x290000, 0x140000], [1, 2, 0x3d0000, 0x20000], [1, 3, 0x3f0000, 0x10000]];
function fixture() {
    const image = new Uint8Array(32); image[0] = 0xe9;
    const table = new Uint8Array(0xc00).fill(0xff);
    const view = new DataView(table.buffer);
    entries.forEach(([type, subtype, offset, size], index) => {
        const start = index * 32;
        view.setUint16(start, 0x50aa, true);
        table[start + 2] = type; table[start + 3] = subtype;
        view.setUint32(start + 4, offset, true); view.setUint32(start + 8, size, true);
    });
    return new Map([['bootloader.bin', image.slice()], ['partitions.bin', table], ['firmware.bin', image.slice()]]);
}
const valid = validateImages(fixture());
assert.deepEqual(valid.map(({address}) => address), [0x1000, 0x8000, 0xe000, 0x10000]);
assert.equal(valid[2].data.length, 0x2000);
assert(valid[2].data.every((byte) => byte === 0xff));
for (const {address, data} of valid) {
    const end = address + Math.ceil(data.length / 4096) * 4096;
    for (const [start, limit] of [[0x9000, 0xe000], [0x3d0000, 0x3f0000]]) {
        assert(end <= start || address >= limit, 'Written sectors must not overlap stored configuration');
    }
}
for (const {name, maxSize} of images) {
    const files = fixture(); files.delete(name);
    assert.throws(() => validateImages(files));
    files.set(name, new Uint8Array(maxSize + 1));
    assert.throws(() => validateImages(files));
}
const wrongChip = fixture(); wrongChip.get('firmware.bin')[12] = 9;
assert.throws(() => validateImages(wrongChip), /ESP32/);
const wrongTable = fixture(); wrongTable.get('partitions.bin')[4] = 1;
assert.throws(() => validateImages(wrongTable), /Partition/);
console.log('Firmware validation: valid bundle, chip mismatch, partition mismatch, sizes and preserved sectors passed.');
