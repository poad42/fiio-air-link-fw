#!/usr/bin/env python3
"""Patch the Linux usbip-host kernel module to allow exporting USB HUB devices.

The stock usbip-host driver refuses hub-class devices in stub_probe:
it compares the USB device descriptor's bDeviceClass against USB_CLASS_HUB
and returns -ENODEV on match. For bus-level debugging (exporting an entire
hub over USBIP) that check must go.

This script locates the compiled check pattern in the module's .text section
and NOPs it out. Pattern (x86_64, generated for 7.x kernels):

    cmpb $0x09, <off>(%rbx)   ; 80 bb e4 03 00 00 09   (7 bytes)
    je  <stub_probe+0xf4>     ; 0f 84 <rel32>           (6 bytes)

Both instructions together are replaced with 13 NOPs. If your kernel's
compilation differs, locate stub_probe with objdump and adapt.

Usage: sudo python3 patch_usbip_host_module.py [path-to-usbip-host.ko]
       (uncompressed .ko; decompress .ko.zst first: zstd -d -c mod.ko.zst)
Then:  sudo cp patched.ko /lib/modules/$(uname -r)/updates/usbip-host.ko
       sudo depmod -a && sudo modprobe -r usbip_host && sudo modprobe usbip_host
"""
import sys, struct

CMP_JE = bytes.fromhex('80bbe403000009' + '0f84')  # cmpb $9,+off(%rbx); je rel32

def patch(path):
    data = bytearray(open(path, 'rb').read())
    # stub_probe lives early in .text; scan the whole file for the pattern
    hits = []
    i = 0
    while True:
        j = data.find(CMP_JE, i)
        if j < 0:
            break
        hits.append(j)
        i = j + 1
    if not hits:
        print('pattern not found - module may already be patched or use another layout')
        return 1
    for off in hits:
        print(f'patching cmpb/je at file offset {off:#x}')
        for k in range(13):
            data[off + k] = 0x90
    out = path.rsplit('.ko', 1)[0] + '-hubpatched.ko'
    open(out, 'wb').write(bytes(data))
    print(f'wrote {out}')
    return 0

if __name__ == '__main__':
    sys.exit(patch(sys.argv[1] if len(sys.argv) > 1 else './usbip-host.ko'))
