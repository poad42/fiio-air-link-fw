from vncdotool import api
import time, sys
c = api.connect('127.0.0.1::5900')
c.timeout = 30
x, y = int(sys.argv[1]), int(sys.argv[2])
c.mouseMove(x, y); time.sleep(0.2)
c.mouseDown(1); time.sleep(0.05); c.mouseUp(1)
time.sleep(1)
c.captureScreen('/tmp/s6.png')
