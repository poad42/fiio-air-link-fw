#!/usr/bin/env python3
from vncdotool import api
import time, sys
c = api.connect('127.0.0.1::5900')
c.timeout = 30

def typech(ch):
    shiftmap = {':':';','"':"'",'@':'2','#':'3','$':'4','%':'5','^':'6','&':'7','*':'8','(':'9',')':'0',
                '<':',','>':'.','?':'/','_':'-','+':'=','|':'\\','~':'`','{':'[','}':']'}
    if ch.isupper():
        c.keyDown('shift'); time.sleep(0.04)
        c.keyPress(ch.lower()); time.sleep(0.04)
        c.keyUp('shift'); time.sleep(0.04)
    elif ch in shiftmap:
        c.keyDown('shift'); time.sleep(0.04)
        c.keyPress(shiftmap[ch]); time.sleep(0.04)
        c.keyUp('shift'); time.sleep(0.04)
    else:
        c.keyPress(ch); time.sleep(0.04)

def typestr(s):
    for ch in s:
        typech(ch)
    c.keyPress('return'); time.sleep(0.3)

cmd = sys.argv[1] if len(sys.argv) > 1 else 'echo hello'
typestr(cmd)
time.sleep(int(sys.argv[2]) if len(sys.argv) > 2 else 8)
c.captureScreen('/tmp/s5.png')
