export const images = [
    {name: 'bootloader.bin', address: 0x1000, maxSize: 0x7000},
    {name: 'partitions.bin', address: 0x8000, maxSize: 0x1000},
    {name: 'firmware.bin', address: 0x10000, maxSize: 0x140000},
];

export function serverImageUrls(manifest) {
    const urls = new Map();
    const missing = [];
    for (const {name} of images) {
        const url = manifest.download_urls?.[name];
        if (!manifest.files?.[name] || typeof url !== 'string' || !url.startsWith('/api/firmware/')) {
            missing.push(name);
        } else {
            urls.set(name, url);
        }
    }
    if (missing.length) throw new Error(`Bộ nạp USB trên máy chủ thiếu ${missing.join(', ')}. Bạn có thể chọn đủ ba tệp từ cùng một bản build.`);
    return urls;
}

// Match cors/geodetic/esp32/partitions.csv before writing any flash sectors.
const partitions = [[1, 2, 0x9000, 0x5000], [1, 0, 0xe000, 0x2000], [0, 16, 0x10000, 0x140000], [0, 17, 0x150000, 0x140000], [1, 130, 0x290000, 0x140000], [1, 2, 0x3d0000, 0x20000], [1, 3, 0x3f0000, 0x10000]];

export function validateImages(files) {
    for (const image of images) {
        const data = files.get(image.name);
        if (!data?.length || data.length > image.maxSize) throw new Error(`${image.name}: dung lượng không hợp lệ cho TDM240x.`);
        if (image.name !== 'partitions.bin' && (data.length < 24 || data[0] !== 0xe9 || data[12] !== 0 || data[13] !== 0)) {
            throw new Error(`${image.name}: cần ảnh firmware cho ESP32, không phải ESP32-S3/C3 hoặc file merged.`);
        }
    }
    const bytes = files.get('partitions.bin');
    const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    const entries = [];
    for (let offset = 0; offset + 32 <= bytes.length && view.getUint16(offset, true) === 0x50aa; offset += 32) {
        entries.push([bytes[offset + 2], bytes[offset + 3], view.getUint32(offset + 4, true), view.getUint32(offset + 8, true)]);
    }
    if (JSON.stringify(entries) !== JSON.stringify(partitions)) throw new Error('Partition không khớp base TDM240x hiện tại. Hãy chọn đúng bản build.');
    // Invalidated OTA selection makes the bootloader start app0 after a USB update.
    // This touches only otadata; nvs and agent_state remain outside written ranges.
    return [
        ...images.map(({name, address}) => ({data: files.get(name), address})),
        {data: new Uint8Array(0x2000).fill(0xff), address: 0xe000},
    ].sort((a, b) => a.address - b.address);
}
