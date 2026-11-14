import { images, validateImages } from './firmware.js';

export function bindMobileBase() {
    if (!document.getElementById('mobileBasePage')) return;
    const $ = (id) => document.getElementById(id);
    const supported = Boolean(navigator.serial && window.isSecureContext);
    let port = null;
    let reader = null;
    let reading = null;
    let monitoring = false;
    let busy = false;
    let changingPort = false;
    let sending = false;
    let fileSequence = 0;
    let firmware = null;
    let log = '';
    let terminal = null;
    if (window.Terminal && window.FitAddon?.FitAddon) {
        terminal = new window.Terminal({disableStdin: true, convertEol: true, fontFamily: '"DM Mono", monospace', fontSize: 13, scrollback: 5000, theme: {background: '#020808', foreground: '#d8f3ed'}});
        const fit = new window.FitAddon.FitAddon();
        terminal.loadAddon(fit);
        terminal.open($('baseTerminal'));
        new ResizeObserver(() => fit.fit()).observe($('baseTerminal'));
        requestAnimationFrame(() => fit.fit());
    }
    const write = (text) => {
        text = String(text);
        log = (log + text).slice(-1000000);
        if (terminal) terminal.write(text);
        else $('baseTerminal').textContent = log;
    };
    const note = (text) => write(`\r\n[${new Date().toLocaleTimeString()}] ${text}\r\n`);
    const error = (message = '') => {
        $('baseError').hidden = !message;
        $('baseError').textContent = message;
        if (message) note(message);
    };
    function update() {
        const locked = busy || changingPort || sending;
        $('baseConnect').disabled = locked || !supported || monitoring;
        $('baseDisconnect').disabled = locked || !port;
        $('baseFiles').disabled = busy;
        $('baseFlash').disabled = locked || !port || !firmware;
        $('baseBaud').disabled = locked;
        $('baseCommand').disabled = locked || !monitoring;
        $('baseSend').disabled = locked || !monitoring;
        $('basePortDot').classList.toggle('online', monitoring);
        let portStatus = monitoring ? 'USB đã kết nối' : 'Chưa kết nối';
        if (changingPort) portStatus = 'Đang chuyển cổng…';
        if (busy) portStatus = 'Đang nạp firmware…';
        $('basePortStatus').textContent = portStatus;
        const monitorStatus = monitoring ? `${$('baseBaud').value} baud · Trực tiếp` : 'Đang chờ USB';
        $('baseMonitorState').textContent = busy ? 'Log nạp firmware' : monitorStatus;
        $('baseConnectLabel').textContent = port ? 'Kết nối lại USB' : 'Kết nối USB';
        $('baseFlash').setAttribute('aria-busy', String(busy));
    }
    async function stopMonitor() {
        monitoring = false;
        if (reader) await reader.cancel().catch(() => {});
        if (reading) await reading;
        reading = null;
        if (port?.readable || port?.writable) await port.close();
    }
    async function startMonitor() {
        await port.open({baudRate: Number($('baseBaud').value)});
        // Release reset/boot signals after opening the serial port.
        await port.setSignals({dataTerminalReady: false, requestToSend: false});
        monitoring = true;
        update();
        note(`Serial Monitor mở ở ${$('baseBaud').value} baud.`);
        reading = (async () => {
            const decoder = new TextDecoder();
            reader = port.readable.getReader();
            try {
                while (monitoring) {
                    const {value, done} = await reader.read();
                    if (done) break;
                    write(decoder.decode(value, {stream: true}));
                }
            } catch (cause) {
                if (monitoring) error(`Mất kết nối serial: ${cause.message}`);
            } finally {
                write(decoder.decode());
                reader.releaseLock();
                reader = null;
                monitoring = false;
                update();
            }
        })();
    }
    $('baseConnect').addEventListener('click', async () => {
        if (busy || changingPort || sending) return;
        changingPort = true;
        update();
        try {
            error();
            const selected = await navigator.serial.requestPort();
            await stopMonitor();
            port = selected;
            const info = port.getInfo();
            $('basePortName').textContent = info.usbVendorId ? `USB ${info.usbVendorId.toString(16).padStart(4, '0')}:${info.usbProductId.toString(16).padStart(4, '0')}` : 'Cổng serial đã chọn';
            await startMonitor();
        } catch (cause) {
            if (cause.name !== 'NotFoundError') error(`Không mở được USB. Đóng ứng dụng đang giữ cổng và thử lại. ${cause.message}`);
        } finally { changingPort = false; update(); }
    });
    $('baseDisconnect').addEventListener('click', async () => {
        if (busy || changingPort || sending) return;
        changingPort = true;
        update();
        try { await stopMonitor(); port = null; note('Đã ngắt kết nối USB.'); }
        catch (cause) { error(cause.message); }
        changingPort = false;
        update();
    });
    $('baseBaud').addEventListener('change', async () => {
        if (!monitoring || busy || changingPort || sending) return;
        changingPort = true;
        update();
        try { await stopMonitor(); await startMonitor(); }
        catch (cause) { error(cause.message); }
        finally { changingPort = false; update(); }
    });
    async function selectFiles(selected) {
        if (busy) return;
        const sequence = ++fileSequence;
        firmware = null;
        error();
        update();
        const files = new Map([...selected].map((file) => [file.name.toLowerCase(), file]));
        const list = $('baseFileList');
        list.replaceChildren(...images.map(({name}) => {
            const row = document.createElement('li');
            const label = document.createElement('span');
            label.textContent = name;
            const size = document.createElement('small');
            size.textContent = files.has(name) ? `${(files.get(name).size / 1024).toFixed(1)} KB` : 'Chưa chọn';
            row.classList.toggle('is-ready', files.has(name));
            row.append(label, size);
            return row;
        }));
        try {
            const missing = images.filter(({name}) => !files.has(name));
            if (missing.length) throw new Error(`Còn thiếu: ${missing.map(({name}) => name).join(', ')}. Chọn cả 3 tệp trong cùng một lần.`);
            const data = new Map(await Promise.all(images.map(async ({name, maxSize}) => {
                if (files.get(name).size > maxSize) throw new Error(`${name} vượt dung lượng cho phép.`);
                return [name, new Uint8Array(await files.get(name).arrayBuffer())];
            })));
            const validated = validateImages(data);
            if (sequence !== fileSequence) return;
            firmware = validated;
            $('baseFlashStatus').textContent = 'Bộ firmware hợp lệ. Sẵn sàng nạp vào ESP32.';
            $('baseProgress').value = 0;
            $('basePercent').textContent = '0%';
            note('Đã kiểm tra firmware ESP32 và partition TDM240x.');
        } catch (cause) { if (sequence === fileSequence) error(cause.message); }
        update();
    }
    $('baseFiles').addEventListener('change', (event) => selectFiles(event.target.files));
    for (const type of ['dragover', 'dragleave', 'drop']) $('baseDrop').addEventListener(type, (event) => {
        event.preventDefault();
        $('baseDrop').classList.toggle('is-dragging', type === 'dragover' && !busy);
        if (type === 'drop') void selectFiles(event.dataTransfer.files);
    });
    $('baseFlash').addEventListener('click', async () => {
        if (busy || changingPort || sending || !port || !firmware) return;
        busy = true;
        update();
        error();
        let transport;
        let flashed = false;
        let reset = false;
        try {
            await stopMonitor();
            $('baseFlashStatus').textContent = 'Đang tải công cụ nạp…';
            const {ESPLoader, Transport} = await import('../vendor/esptool-js-0.7.1.js');
            transport = new Transport(port, true);
            const loader = new ESPLoader({transport, baudrate: 115200, terminal: {clean() {}, write, writeLine: (line) => write(`${line}\r\n`)}});
            $('baseFlashStatus').textContent = 'Đang kết nối bootloader. Nếu cần, giữ nút BOOT trên ESP32.';
            const chip = await loader.main();
            if (loader.chip?.CHIP_NAME !== 'ESP32') throw new Error(`Chip ${chip} không khớp firmware ESP32 TDM240x.`);
            note(`Đã nhận diện ${chip}. Bắt đầu nạp.`);
            const totalBytes = firmware.reduce((sum, image) => sum + image.data.length, 0);
            await loader.writeFlash({fileArray: firmware, flashMode: 'keep', flashFreq: 'keep', flashSize: 'keep', eraseAll: false, compress: true,
                reportProgress: (index, written, total) => {
                    const previous = firmware.slice(0, index).reduce((sum, image) => sum + image.data.length, 0);
                    const percent = Math.min(100, Math.floor((previous + firmware[index].data.length * written / total) / totalBytes * 100));
                    $('baseProgress').value = percent;
                    $('basePercent').textContent = `${percent}%`;
                    $('baseFlashStatus').textContent = `Đang ghi firmware · ${percent}%`;
                },
            });
            flashed = true;
            await loader.after('hard_reset');
            reset = true;
            $('baseProgress').value = 100;
            $('basePercent').textContent = '100%';
            $('baseFlashStatus').textContent = 'Nạp thành công. Đang mở lại Serial Monitor…';
            note('Nạp firmware thành công; đã yêu cầu khởi động lại ESP32.');
        } catch (cause) {
            error(`${flashed ? 'Đã ghi firmware, nhưng chưa khởi động lại được' : 'Nạp firmware thất bại'}: ${cause.message}`);
            $('baseFlashStatus').textContent = flashed ? 'Đã ghi firmware. Nhấn RESET trên ESP32 để khởi động.' : 'Nạp chưa hoàn tất. Kiểm tra kết nối và thử lại.';
        } finally {
            if (transport) await transport.disconnect().catch((cause) => note(`Đóng cổng: ${cause.message}`));
            try { await startMonitor(); if (reset) $('baseFlashStatus').textContent = 'Đã ghi firmware. Theo dõi log để xác nhận thiết bị khởi động.'; }
            catch (cause) { error(`Không mở lại được Serial Monitor: ${cause.message}`); }
            busy = false;
            update();
        }
    });
    $('baseCommandForm').addEventListener('submit', async (event) => {
        event.preventDefault();
        const command = $('baseCommand').value.trim();
        if (!command || !monitoring || busy || changingPort || sending) return;
        let writer;
        sending = true;
        update();
        try { writer = port.writable.getWriter(); await writer.write(new TextEncoder().encode(`${command}\r\n`)); note(`> ${command}`); $('baseCommand').value = ''; }
        catch (cause) { error(cause.message); }
        finally { writer?.releaseLock(); sending = false; update(); }
    });
    $('baseClearLog').addEventListener('click', () => { log = ''; terminal?.clear(); if (!terminal) $('baseTerminal').textContent = ''; });
    $('baseSaveLog').addEventListener('click', () => {
        const url = URL.createObjectURL(new Blob([log], {type: 'text/plain;charset=utf-8'}));
        const link = document.createElement('a');
        link.href = url; link.download = `base-serial-${new Date().toISOString().replace(/[:.]/g, '-')}.log`; link.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
    });
    navigator.serial?.addEventListener('disconnect', (event) => {
        if (event.target !== port) return;
        note('Cáp USB đã bị ngắt.');
        monitoring = false;
        update();
    });
    window.addEventListener('beforeunload', (event) => {
        if (busy) { event.preventDefault(); event.returnValue = ''; }
    });
    if (!supported) $('baseSupport').textContent = 'Trình duyệt chưa hỗ trợ USB serial. Mở Connect bằng Chrome hoặc Edge trên máy tính qua HTTPS hoặc localhost.';
    note('Aitogy Connect · Base di động. Kết nối USB để xem log trực tiếp.');
    update();
}
