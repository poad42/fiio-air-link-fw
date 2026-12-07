#!/usr/bin/env python3
"""Probe a FiiO Air Link dongle (fw <= 1.4.0 personality, VID:PID 2972:0158)
over its vendor HID interface using the legacy 'Tengtai' framing.

Legacy frame (report 7, 446-byte padded):
    [ff][03][00][len][00][1d][00][cmd][payload...]
Responses on the interrupt-IN: [len][ff][03][00][seq][00][1d][01][cmd][data...]

Usage: python3 fiio_probe.py /dev/hidraw2
"""
import os, sys, time, select

DEV = sys.argv[1] if len(sys.argv) > 1 else '/dev/hidraw2'

def drain(fd, secs=1.5, label=''):
    out = []
    end = time.time() + secs
    while time.time() < end:
        r, _, _ = select.select([fd], [], [], 0.15)
        if r:
            try:
                d = os.read(fd, 4096)
                if d:
                    out.append(d)
            except BlockingIOError:
                pass
    for d in out:
        print(f'  [{label}] IN {len(d)}: {d[:40].hex()}')
    if not out:
        print(f'  [{label}] no input')
    return out

def out(fd, data, pad=446):
    """Write legacy frame on report 7."""
    n = os.write(fd, bytes([7]) + bytes(data) + b'\x00' * max(0, pad - len(data)))
    print(f'  wrote rep7 {n}B: {bytes(data)[:24].hex()}')

fd = os.open(DEV, os.O_RDWR)
os.set_blocking(fd, False)

print('idle drain'); drain(fd, 1.0, 'idle')

# version query: cmd 0x00 sub 05
print('legacy version query')
out(fd, bytes.fromhex('ff030000001d0005'))
drain(fd, 1.5, 'ver')       # reply contains ASCII version, e.g. '1.4.0'

# local name: cmd 0x30 sub 00
print('legacy name query')
out(fd, bytes.fromhex('ff030000001d3000'))
drain(fd, 1.5, 'name')      # reply contains ASCII name, e.g. 'FIIO Air Link'

os.close(fd)
