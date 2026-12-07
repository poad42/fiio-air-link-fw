#!/usr/bin/env python3
from vncdotool import api
import time, sys
c = api.connect('127.0.0.1::5900')
c.timeout = 30
# Open elevated cmd: ctrl+esc, type cmd, ctrl+shift+enter
c.keyDown('ctrl'); time.sleep(0.1); c.keyPress('esc'); time.sleep(0.1); c.keyUp('ctrl')
time.sleep(1.5)
for ch in 'cmd':
    c.keyPress(ch); time.sleep(0.05)
time.sleep(0.5)
c.keyDown('ctrl'); c.keyDown('shift'); time.sleep(0.1)
c.keyPress('enter')
time.sleep(0.1)
c.keyUp('shift'); c.keyUp('ctrl')
time.sleep(4)
c.captureScreen('/tmp/s3.png')
print('ok')
