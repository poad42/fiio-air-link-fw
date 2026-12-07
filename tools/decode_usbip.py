import struct, pickle, sys

def parse_pcap(path):
    f = open(path,'rb')
    f.read(24)
    streams = {}
    n = 0
    while True:
        ph = f.read(16)
        if len(ph) < 16: break
        ts, tus, incl, orig = struct.unpack('<IIII', ph)
        data = f.read(incl)
        n += 1
        if len(data) < 20: continue
        eth_proto = struct.unpack('>H', data[0:2])[0]
        l3 = 20
        if eth_proto != 0x0800: continue
        ihl = (data[l3] & 0xf) * 4
        proto = data[l3+9]
        if proto != 6: continue
        tcp_start = l3 + ihl
        sport, dport = struct.unpack('>HH', data[tcp_start:tcp_start+4])
        seqno, = struct.unpack('>I', data[tcp_start+4:tcp_start+8])
        doff = (data[tcp_start+12] >> 4) * 4
        payload = data[tcp_start+doff:]
        if payload:
            streams.setdefault((sport,dport), {})[seqno] = payload
    f.close()
    # reassemble by seq
    out = {}
    for k, d in streams.items():
        buf = b''
        for seq in sorted(d):
            buf += d[seq]
        out[k] = buf
    return out

def decode(path):
    streams = parse_pcap(path)
    c2s = None
    for k, v in streams.items():
        if k[1] == 3240: c2s = v
    if not c2s:
        print('no client->server stream'); return
    print('c2s bytes:', len(c2s))
    off = 0
    seen = set()
    results = []
    while off + 40 <= len(c2s):
        cmd, seq, devid, direction, ep, flags, buflen, start, npkts, interval = struct.unpack('>IIIIIIIIII', c2s[off:off+40])
        if cmd == 1:
            if seq in seen:
                off += 40 + buflen
                continue
            seen.add(seq)
            if ep == 0:
                setup = c2s[off+40:off+48]
                bmReq, bReq = setup[0], setup[1]
                wVal, wIdx, wLen = struct.unpack('<HHH', setup[2:8])
                data = c2s[off+48:off+48+buflen]
                results.append(('CTRL', seq, direction, bmReq, bReq, wVal, wIdx, wLen, data))
            else:
                data = c2s[off+40:off+40+buflen]
                results.append(('EP%02x' % ep, seq, direction, None, None, None, None, buflen, data))
            off += 40 + buflen
        elif cmd == 5:  # unlink
            off += 24
        else:
            off += 4
    print('submits:', len(results))
    return results

if __name__ == '__main__':
    r = decode(sys.argv[1])
    for t in r[:80]:
        if t[0] == 'CTRL':
            _, seq, d, bm, br, wv, wi, wl, dat = t
            print(f'CTRL seq={seq} dir={d} bm={bm:02x} req={br:02x} wVal={wv:04x} wIdx={wi:04x} len={wl}')
            if dat: print('    data:', dat[:48].hex())
        else:
            _, seq, d, _, _, _, _, wl, dat = t
            print(f'{t[0]} seq={seq} dir={d} len={wl}')
            if dat: print('    data:', dat[:48].hex())
