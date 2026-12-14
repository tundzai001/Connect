import { images, serverImageUrls, validateImages } from './firmware.js';
import { backend } from '../api.js';
import { state } from './state.js';

export function cleanVersion(val) {
    return String(val || '').trim().toUpperCase().replace(/^V/, '');
}

const ESP_VERSION_PATTERNS = [
    /\[FIRMWARE\]\s*([Vv]?\d+(?:\.\d+)*(?:-[a-zA-Z0-9_.-]+)?)/,
    /"version"\s*:\s*"([Vv]?\d+(?:\.\d+)*(?:-[a-zA-Z0-9_.-]+)?)"/,
    /(?:ESP32-Agent|Firmware|VERSION)[\s/:]+(v?\d+(?:\.\d+)*(?:-[a-z0-9_.-]+)?)/i,
];

export function bindMobileBase() {
    const page = document.getElementById('mobileBasePage');
    if (!page || page.dataset.bound === 'true') return;
    page.dataset.bound = 'true';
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
    let readyMessage = '';
    let downloadingFirmware = false;
    let log = '';
    let terminal = null;
    let serverFirmware = null;
    let detectedEspVersion = null;

    function updateVersionMatch() {
        const detectedEl = $('espDetectedVersion');
        const badgeEl = $('espVersionMatchBadge');
        if (!detectedEl || !badgeEl) return;

        if (!detectedEspVersion) {
            detectedEl.textContent = 'Chưa phát hiện';
            badgeEl.textContent = port ? 'Chờ đọc log ESP32' : 'Chờ kết nối USB';
            badgeEl.className = 'version-badge is-waiting';
            return;
        }

        detectedEl.textContent = detectedEspVersion;
        const serverVer = serverFirmware?.is_default ? null : serverFirmware?.version;
        if (!serverVer) {
            badgeEl.textContent = 'Chưa xác minh được phiên bản máy chủ';
            badgeEl.className = 'version-badge is-waiting';
            return;
        }
        const isMatched = cleanVersion(detectedEspVersion) === cleanVersion(serverVer);

        if (isMatched) {
            badgeEl.textContent = `Khớp máy chủ (${serverVer}) · Mới nhất`;
            badgeEl.className = 'version-badge is-matched';
        } else {
            badgeEl.textContent = `LỆCH PHIÊN BẢN (ESP: ${detectedEspVersion} ≠ Server: ${serverVer})`;
            badgeEl.className = 'version-badge is-mismatch';
        }
    }

    function checkVersionInText(text) {
        let match = null;
        for (const pat of ESP_VERSION_PATTERNS) {
            match = text.match(pat);
            if (match) break;
        }
        if (match?.[1]) {
            detectedEspVersion = match[1];
            updateVersionMatch();
        }
    }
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
        if (busy && !downloadingFirmware) portStatus = 'Đang nạp firmware…';
        $('basePortStatus').textContent = portStatus;
        const monitorStatus = monitoring ? `${$('baseBaud').value} baud · Trực tiếp` : 'Đang chờ USB';
        $('baseMonitorState').textContent = busy && !downloadingFirmware ? 'Log nạp firmware' : monitorStatus;
        $('baseConnectLabel').textContent = port ? 'Kết nối lại USB' : 'Kết nối USB';
        $('baseFlash').setAttribute('aria-busy', String(busy));
        if ($('btnFetchServerFirmware')) $('btnFetchServerFirmware').disabled = locked;
        if (readyMessage) {
            $('baseFlashStatus').textContent = `${readyMessage} ${port ? 'Sẵn sàng nạp.' : 'Kết nối ESP32 qua USB để nạp.'}`;
        }
        if ($('btnCheckEspVersion')) $('btnCheckEspVersion').disabled = locked || !port || !monitoring;
        updateVersionMatch();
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
                    const chunk = decoder.decode(value, {stream: true});
                    write(chunk);
                    checkVersionInText(chunk);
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
    function renderFirmwareFiles(source = '', data = new Map()) {
        $('baseFileList').replaceChildren(...images.map(({name}) => {
            const row = document.createElement('li');
            const icon = document.createElement('i');
            icon.className = 'bi bi-file-earmark-binary';
            icon.setAttribute('aria-hidden', 'true');
            const label = document.createElement('span');
            label.textContent = name;
            const detail = document.createElement('small');
            const bytes = data.get(name);
            detail.textContent = bytes ? `${source} · ${(bytes.length / 1024).toFixed(1)} KB` : 'Chưa có tệp';
            row.classList.toggle('is-ready', Boolean(bytes));
            row.append(icon, label, detail);
            return row;
        }));
    }

    function stageFirmware(data, validated, source, message) {
        firmware = validated;
        readyMessage = message;
        renderFirmwareFiles(source, data);
        $('baseProgress').value = 0;
        $('basePercent').textContent = '0%';
    }

    async function selectFiles(selected) {
        if (busy) return;
        const sequence = ++fileSequence;
        firmware = null;
        readyMessage = '';
        $('baseFlashStatus').textContent = 'Đang kiểm tra tệp firmware…';
        renderFirmwareFiles();
        error();
        update();
        const files = new Map([...selected].map((file) => [file.name.toLowerCase(), file]));
        try {
            const missing = images.filter(({name}) => !files.has(name));
            if (missing.length) throw new Error(`Còn thiếu: ${missing.map(({name}) => name).join(', ')}. Chọn cả 3 tệp trong cùng một lần.`);
            const data = new Map(await Promise.all(images.map(async ({name, maxSize}) => {
                if (files.get(name).size > maxSize) throw new Error(`${name} vượt dung lượng cho phép.`);
                return [name, new Uint8Array(await files.get(name).arrayBuffer())];
            })));
            const validated = validateImages(data);
            if (sequence !== fileSequence) return;
            stageFirmware(data, validated, 'Đã chọn từ máy', 'Bộ firmware hợp lệ.');
            note('Đã kiểm tra firmware ESP32 và partition TDM240x.');
        } catch (cause) {
            if (sequence !== fileSequence) return;
            $('baseFlashStatus').textContent = 'Chưa có bộ firmware hợp lệ.';
            error(cause.message);
        }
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
        readyMessage = '';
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
        detectedEspVersion = null;
        update();
    });

    $('btnCheckEspVersion')?.addEventListener('click', async () => {
        if (!port || !monitoring || busy || sending) return;
        note('Đang gửi lệnh yêu cầu thông tin phiên bản tới ESP32…');
        let writer;
        try {
            writer = port.writable.getWriter();
            await writer.write(new TextEncoder().encode('ATG\r\n'));
        } catch (cause) {
            error(cause.message);
        } finally {
            writer?.releaseLock();
        }
    });

    $('btnFetchServerFirmware')?.addEventListener('click', async () => {
        if (busy || changingPort || sending) return;
        ++fileSequence;
        downloadingFirmware = true;
        busy = true;
        firmware = null;
        readyMessage = '';
        $('baseFiles').value = '';
        renderFirmwareFiles();
        update();
        error();
        $('baseFlashStatus').textContent = 'Đang tải firmware từ máy chủ…';
        try {
            const manifest = await loadServerFirmware();
            if (!manifest) throw new Error('Chưa kết nối được kho firmware. Vui lòng thử lại hoặc chọn tệp từ máy.');
            const urls = serverImageUrls(manifest);
            const downloads = await Promise.all(Array.from(urls, async ([name, url]) => {
                const response = await fetch(url, {credentials: 'same-origin'});
                if (!response.ok) throw new Error(`Không tải được ${name} (HTTP ${response.status}).`);
                return [name, new Uint8Array(await response.arrayBuffer())];
            }));
            const data = new Map(downloads);
            const serverVer = manifest.version;
            stageFirmware(data, validateImages(data), 'Đã tải từ máy chủ', `Đã tải firmware ${serverVer} từ máy chủ.`);
            note(`Đã tải và kiểm tra bộ firmware máy chủ (${serverVer}).`);
        } catch (cause) {
            $('baseFlashStatus').textContent = 'Không tải được bộ nạp USB.';
            error(`Không tải được firmware từ máy chủ: ${cause.message}`);
        } finally {
            downloadingFirmware = false;
            busy = false;
            update();
        }
    });

    $('btnOpenUploadFirmware')?.addEventListener('click', () => {
        const dialog = $('uploadFirmwareDialog');
        if (dialog) {
            if ($('uploadFwError')) $('uploadFwError').hidden = true;
            if ($('uploadFwSuccess')) $('uploadFwSuccess').hidden = true;
            dialog.showModal();
        }
    });

    $('uploadFirmwareForm')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        const errEl = $('uploadFwError');
        const succEl = $('uploadFwSuccess');
        if (errEl) errEl.hidden = true;
        if (succEl) succEl.hidden = true;
        const version = $('uploadFwVersion')?.value.trim();
        const file = $('uploadFwFiles')?.files?.[0];
        if (!version || file?.name !== 'firmware.bin') {
            if (errEl) {
                errEl.textContent = 'Nhập phiên bản và chọn tệp firmware.bin.';
                errEl.hidden = false;
            }
            return;
        }
        const formData = new FormData();
        formData.append('version', version);
        formData.append('files', file);
        try {
            const res = await backend.uploadFirmware(formData);
            if (succEl) {
                succEl.textContent = res.message || 'Tải lên firmware thành công!';
                succEl.hidden = false;
            }
            await loadServerFirmware();
            setTimeout(() => {
                $('uploadFirmwareDialog')?.close();
            }, 1200);
        } catch (cause) {
            if (errEl) {
                errEl.textContent = cause.message;
                errEl.hidden = false;
            }
        }
    });

    async function loadServerFirmware() {
        const versionLabel = $('serverFirmwareVer');
        try {
            serverFirmware = await backend.firmwareLatest();
            if (versionLabel) versionLabel.textContent = serverFirmware.is_default ? 'Chưa có bản phát hành' : serverFirmware.version || 'Chưa rõ';
        } catch {
            serverFirmware = null;
            if (versionLabel) versionLabel.textContent = 'Kho firmware chưa sẵn sàng';
        }
        updateVersionMatch();
        const canUpload = state.user?.role === 'admin' || state.user?.role === 'owner';
        if ($('btnOpenUploadFirmware')) $('btnOpenUploadFirmware').hidden = !canUpload;
        return serverFirmware;
    }
    void loadServerFirmware();
    window.addEventListener('beforeunload', (event) => {
        if (busy) { event.preventDefault(); event.returnValue = ''; }
    });
    if (!supported) $('baseSupport').textContent = 'Trình duyệt chưa hỗ trợ USB serial. Mở Connect bằng Chrome hoặc Edge trên máy tính qua HTTPS hoặc localhost.';
    note('Aitogy Connect · Base di động. Kết nối USB để xem log trực tiếp.');
    update();
}
