# Base di động: USB firmware and Serial Monitor

Open `/mobile-base` in desktop Chrome or Edge over HTTPS (localhost also works).
USB access belongs to the browser computer, so the Connect server does not need
a serial driver or a local companion service. Close other applications holding
the serial port before connecting. Selecting a USB port opens Serial Monitor at
115200 baud. The monitor supports baud changes, sending newline-terminated ATG
commands, clearing output and downloading the last 1 MB of logs.

Build the firmware project `cors/geodetic/esp32`:

```sh
pio run -e tdm240x_dev_general
```

Select these three files together from `.pio/build/tdm240x_dev_general/`:

- `bootloader.bin`
- `partitions.bin`
- `firmware.bin`

Connect checks ESP32 image headers, file sizes and the partition layout against
the current TDM240x profile before enabling upload. Files stay in browser memory;
the application does not upload firmware or serial logs to the server.

The uploader uses Espressif's vendored `esptool-js` 0.7.1 from
`frontend/js/vendor/`, served from `/assets/vendor/`, with its Apache 2.0 license. It writes the bootloader at
`0x1000`, partition table at `0x8000` and application at `0x10000`. It invalidates
the OTA selection by writing an erased 8 KB image at `0xe000`, so the existing
bootloader selects app0 even when an earlier OTA update selected app1. No chip
erase is requested. NVS at `0x9000` and agent state at `0x3d0000` are outside the
written ranges. A different partition layout requires updating the profile and
reviewing preservation of these ranges.

The monitor releases its reader and serial port before flashing. After writing,
Connect requests a hardware reset, closes the bootloader transport and reopens
Serial Monitor. A successful write does not prove firmware startup: inspect the
boot log and device operation. If automatic bootloader entry fails, hold BOOT
while connecting; some boards also require a manual RESET afterward.

Firmware header and partition checks establish format compatibility, not source
authenticity. Select all images from one trusted build. Physical USB flashing
and boot behavior still require validation on the target board.
