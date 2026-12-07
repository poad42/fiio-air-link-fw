from vncdotool import api
import time
c = api.connect('127.0.0.1::5900')
c.timeout = 30
time.sleep(3)
c.captureScreen('/tmp/s7.png')
