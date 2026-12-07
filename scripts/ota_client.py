#!/usr/bin/env python3
"""FiiO Air Link OTA update client (app-level DFU, fw 1.4.0 personality 2972:0158).

Implements the vendor OTA protocol over the vendor HID feature/intr reports:
  - feature report 3 (62 B): [len=1+n][msg_id][payload...]  via HID ioctl
  - output report 5 (254 B): [len=3+n][cmd_id][len_hi][len_lo][payload]
  - cmd_id(t) = abs(t - 33)
Message IDs (REQ/CFM): CONN 2/-, SYNC 52/20, START 34/2, STARTDATA 54,
DATA_BYTES_CFM 3, DATA 37, XFER_COMPLETE 11/45, PROCEED_COMMIT 47,
COMMIT 49/15, COMPLETE 18, ERRWARN 17, CSR_VALID 55/23, VERSION 58/26.

NOTE: transfers complete but fw 1.4.0 rejects 2.2.0/2.3.0 .bin images with
ERRWARN 0x3d = UPGRADE_HOST_ERROR_OEM_VALIDATION_FAILED_FOOTER (hardware-
enforced). The working update path is ISP over the debug interface, see
README.md. This client is kept as protocol documentation.

Usage: python3 ota_client.py <firmware.bin>
"""
import os,sys,time,select,fcntl,glob
FEAT_LEN=62; OUT_LEN=254; CMD_OFF=33; CHUNK=249
M=dict(DEVINFO_REQ=25,DEVINFO_CFM=26,SYNC_REQ=52,SYNC_CFM=20,START_REQ=34,START_CFM=2,
 STARTDATA_REQ=54,DATA_BYTES_CFM=3,DATA=37,ABORT_REQ=40,ABORT_CFM=8,XFER_COMPLETE_IND=11,
 XFER_COMPLETE_RES=45,PROCEED_COMMIT=47,COMMIT_REQ=49,COMMIT_CFM=15,COMPLETE=18,ERRWARN=17,
 CSR_VALID_REQ=55,CSR_VALID_CFM=23,VERSION_REQ=58,VERSION_CFM=26,CONN_REQ=2,DISC_REQ=7)
def cmd_id(t):
    e=abs(t-CMD_OFF); return e if e<=128 else e//2
def find_hidraw(strict=True):
    cands=[]
    for p in glob.glob('/sys/class/hidraw/hidraw*'):
        try: u=open(p+'/device/uevent').read()
        except Exception: continue
        if '00002972' not in u: continue
        if 'input1' in u: return '/dev/'+os.path.basename(p)
        cands.append('/dev/'+os.path.basename(p))
    return cands[0] if cands and not strict else (cands[0] if cands else None)
class Dev:
    def __init__(s):
        s.path=find_hidraw(); s.fd=os.open(s.path,os.O_RDWR)
    def reopen(s,timeout=40):
        try: os.close(s.fd)
        except Exception: pass
        end=time.time()+timeout
        while time.time()<end:
            p=find_hidraw()
            if p:
                try:
                    s.fd=os.open(p,os.O_RDWR); s.path=p; return True
                except Exception: pass
            time.sleep(0.3)
        return False
    def feat(s,msg,payload=b''):
        p=bytearray(FEAT_LEN); p[0]=1+len(payload); p[1]=msg; p[2:2+len(payload)]=payload
        buf=bytearray(bytes([3])+bytes(p))
        fcntl.ioctl(s.fd,0xC0000000|(len(buf)<<16)|0x4806,buf,True)
    def out(s,msg,payload=b''):
        assert len(payload)<=252, len(payload)
        p=bytearray(OUT_LEN); p[0]=3+len(payload); p[1]=cmd_id(msg)
        p[2]=(len(payload)>>8)&255; p[3]=len(payload)&255; p[4:4+len(payload)]=payload
        os.write(s.fd,bytes([5])+bytes(p))
    def read(s,secs):
        end=time.time()+secs; got=[]
        while time.time()<end:
            r,_,_=select.select([s.fd],[],[],0.02)
            if r:
                try:
                    d=os.read(s.fd,4096)
                    if d: got.append(d)
                except (BlockingIOError,OSError): pass
        return got
    def wait(s,msgid,secs=5.0):
        end=time.time()+secs
        while time.time()<end:
            for d in s.read(0.1):
                if d[0]==6 and len(d)>=3 and d[2]==msgid: return d[1:]
        return None
def log(*a): print(*a,flush=True)
def main(img):
    data=open(img,'rb').read(); total=len(data)
    log(f"image {total} bytes")
    d=Dev(); log("hidraw",d.path)
    keys=bytes([1,2,3,4])
    d.feat(M['CONN_REQ']); log("conn",(d.wait(2,3) or b'').hex())
    d.out(M['VERSION_REQ']); r=d.wait(M['VERSION_CFM'],3); log("ver",r.hex() if r else None)
    d.out(M['SYNC_REQ'],keys); log("sync1",(d.wait(M['SYNC_CFM'],5) or b'').hex())
    d.out(M['ABORT_REQ']); log("abort",(d.wait(M['ABORT_CFM'],5) or b'').hex()); time.sleep(3)
    d.out(M['SYNC_REQ'],keys); log("sync2",(d.wait(M['SYNC_CFM'],5) or b'').hex())
    d.out(M['START_REQ']); log("start",(d.wait(M['START_CFM'],5) or b'').hex())
    d.out(M['STARTDATA_REQ']); r=d.wait(M['DATA_BYTES_CFM'],5)
    if not r: log("FAIL no startdata"); return
    idx=0; lastpct=-1; rounds=0
    while True:
        n=r[4:]; cred=(n[0]<<24)|(n[1]<<16)|(n[2]<<8)|n[3]
        if cred<=0: log("credit 0, stop"); break
        take=min(cred,total-idx)
        sent=0
        while sent<take:
            c=min(CHUNK,take-sent)
            more=1 if idx+sent+c>=total else 0
            d.out(M['DATA'],bytes([more])+data[idx+sent:idx+sent+c])
            sent+=c
        idx+=take; rounds+=1
        pct=int(100*idx/total)
        if pct>=lastpct+5: log(f"  {idx}/{total} {pct}% (rounds {rounds})"); lastpct=pct
        if idx>=total: break
        r=d.wait(M['DATA_BYTES_CFM'],8)
        if not r:
            log("no credit -> checking for other events")
            for x in d.read(1.0):
                if x[0]==6: log("  IN",x[1:].hex())
            break
    log("transfer done, validating")
    time.sleep(1)
    d.out(M['CSR_VALID_REQ'])
    end=time.time()+120; rebooted=False
    while time.time()<end:
        for x in d.read(0.3):
            if x[0]!=6: continue
            log("  IN",x[1:].hex())
            if x[2]==M['ERRWARN']: log("ERRWARN"); return
            if x[2]==M['CSR_VALID_CFM']:
                time.sleep(2); d.out(M['CSR_VALID_REQ'])
            if x[2]==M['XFER_COMPLETE_IND']:
                d.out(M['XFER_COMPLETE_RES'],bytes([0])); log("  xfer complete, rebooting"); rebooted=True; end=time.time()+2
    log("waiting for re-enumeration")
    if not d.reopen(45): log("FAIL device did not return"); return
    log("reopened",d.path); time.sleep(3)
    d.feat(M['CONN_REQ']); log("conn2",(d.wait(2,3) or b'').hex()); time.sleep(0.3)
    r=d.wait(M['SYNC_CFM'],1)
    d.out(M['SYNC_REQ'],keys); r=d.wait(M['SYNC_CFM'],6); log("sync3",r.hex() if r else None)
    if not r: log("FAIL no sync3"); return
    d.out(M['START_REQ']); log("start2",(d.wait(M['START_CFM'],6) or b'').hex())
    d.out(M['PROCEED_COMMIT'],bytes([0])); log("proceed commit")
    log("commit",(d.wait(M['COMMIT_CFM'],10) or b'').hex())
    d.out(M['COMMIT_REQ'],bytes([0])); log("commit check")
    end=time.time()+40
    while time.time()<end:
        for x in d.read(0.3):
            if x[0]==6: log("  IN",x[1:].hex())
    log("DONE")
main(sys.argv[1])
