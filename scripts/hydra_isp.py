#!/usr/bin/env python3
"""FiiO Air Link / QCC518x Hydra USBDBG ISP client over hidraw (iface 1).

Implements the PDU protocol reverse-engineered from HydProtocols.dll:
  IDENTIFY_REQ  = 0x1e, ERASE_REQ = 0x2a, WRITE_REQ = 0x26, REBOOT = 0x30
Packet layout (from scratch/hp.asm):
  Tool PDU: [u16 LE pdu_id][u16 flags: (arg0&0xf)|((arg1&0xf)<<4)|(wordcount<<9)][payload...]
  IDENTIFY: 4 bytes total [1e][nibbles][0][0]
  WRITE:    [26][u16 wordcount<<9|nibbles][u32 LE byteaddr][BE u16 payload words x<=128]
  Response: opcode@0, u16 BE len@2, dword result@4, data after.

Transport framing over the vendor HID interface (reports 1/5/7 out, 2/6/8 in)
is unknown for USBDBG; we try multiple framings. The OTA protocol used
report 5 with [len][cmdid|0x21-x][lenHi][lenLo][payload]; USBDBG may use the
same reports with its own header.
"""
import os, sys, time, struct, select

HIDRAW = '/dev/hidraw14'

class Hid:
    def __init__(self, path):
        self.fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
    def read(self, timeout=2.0):
        r, _, _ = select.select([self.fd], [], [], timeout)
        if not r:
            return None
        return os.read(self.fd, 512)
    def drain(self):
        out = []
        while True:
            d = self.read(0.3)
            if d is None:
                break
            out.append(d)
        return out
    def write(self, rid, payload, pad):
        buf = bytes([rid]) + bytes(payload)
        buf = buf.ljust(pad + 1, b'\x00')
        os.write(self.fd, buf[:pad + 1])
    def close(self):
        os.close(self.fd)

def hx(b, n=None):
    if b is None:
        return 'None'
    return ' '.join(f'{x:02x}' for x in (b if n is None else b[:n]))

def probe_all(hid):
    """Try every framing/report combination for IDENTIFY_REQ and report what answers."""
    tests = []
    raw = bytes([0x1e, 0x00, 0x00, 0x00])
    # framing A: raw PDU in the payload area
    for rid, pad in ((1, 62), (5, 254), (7, 446)):
        tests.append((f'r{rid} raw-pdu', rid, pad, raw))
    # framing B: OTA-style [len][cmdid][lenHi][lenLo] wrapping the PDU
    for rid, pad in ((1, 62), (5, 254)):
        tests.append((f'r{rid} ota-len', rid, pad,
                      bytes([0x04, 0x1e, 0x00, 0x00, 0x00])))
    # framing C: OTA-style but len includes header differently
    for rid, pad in ((5, 254),):
        tests.append((f'r{rid} ota-len2', rid, pad,
                      bytes([0x05, 0x1e, 0x00, 0x00, 0x00])))
    # framing D: len = total frame length including itself
    for rid, pad in ((5, 254),):
        tests.append((f'r{rid} ota-len3', rid, pad,
                      bytes([0x06, 0x1e, 0x00, 0x00, 0x00])))
    # framing E: legacy vendor header ff 03 00 len 00 1d cmd ...
    for rid, pad in ((7, 446),):
        tests.append((f'r{rid} legacy', rid, pad,
                      bytes([0xff, 0x03, 0x00, 0x08, 0x00, 0x1d, 0x1e, 0x00, 0x00, 0x00])))
    results = []
    for name, rid, pad, payload in tests:
        try:
            hid.write(rid, payload, pad)
        except OSError as e:
            results.append((name, f'OSError {e}'))
            continue
        rsp = hid.read(1.5)
        results.append((name, hx(rsp, 40) if rsp else 'no response'))
        # drain extra
        hid.drain()
    return results

def main():
    hid = Hid(HIDRAW)
    print(f'opened {HIDRAW}')
    for d in hid.drain():
        print('drain:', hx(d, 32))
    print('--- probing IDENTIFY framings ---')
    for name, res in probe_all(hid):
        print(f'{name:16s} {res}')
    # sanity: legacy version query
    print('--- sanity: legacy fw version ---')
    try:
        hid.write(7, bytes([0xff, 0x03, 0x00, 0x08, 0x00, 0x1d, 0x00, 0x05]), 446)
        d = hid.read(2.0)
        print('legacy rsp:', hx(d, 24) if d else 'no response')
    except OSError as e:
        print(f'legacy OSError {e}')
    hid.close()

if __name__ == '__main__':
    main()
