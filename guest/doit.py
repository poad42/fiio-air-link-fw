#!/usr/bin/env python3
"""VNC helper for the FiiO Windows guest. Usage:
   doit.py click X Y [wait]
   doit.py type "<text>" [wait]
   doit.py key <keyname> [wait]
   doit.py serve  (start HTTP control server on port 9999)
"""
import sys, time, os
from vncdotool import api

VNC = '127.0.0.1::5900'

def get_client():
    return api.connect(VNC)

def typech(c, keydelay=0.06):
    """Type a single char with explicit shift handling for QEMU VNC."""
    shift_chars = {'!':'1','"':"'",'#':'3','$':'4','%':'5','&':'7','(': '9',')':'0',
                   ':':';','<':',','>':'.','?':'/','_':'-','+':'=','|':'\\',
                   '@':'2','^':'6','~':'`','{':'[','}':']','*':'8'}
    upper = c.isupper()
    if c in shift_chars:
        base = shift_chars[c]
        client.keyDown('shift'); time.sleep(keydelay)
        client.keyPress(base); time.sleep(keydelay)
        client.keyUp('shift'); time.sleep(keydelay)
        return
    if upper or c in '!@#$%^&*():"<>?_+|{}':
        base = c.lower() if upper else c
        client.keyDown('shift'); time.sleep(keydelay)
        client.keyPress(base); time.sleep(keydelay)
        client.keyUp('shift'); time.sleep(keydelay)
        return
    if c == ' ':
        client.keyPress('space'); time.sleep(keydelay)
        return
    if c == '\n':
        client.keyPress('return'); time.sleep(keydelay)
        return
    if c == '\\':
        client.keyPress('backslash'); time.sleep(keydelay)
        return
    if c == '/':
        client.keyPress('slash'); time.sleep(keydelay)
        return
    if c == '.':
        client.keyPress('dot'); time.sleep(keydelay)
        return
    if c == '-':
        client.keyPress('minus'); time.sleep(keydelay)
        return
    if c == '=':
        client.keyPress('equal'); time.sleep(keydelay)
        return
    client.keyPress(c); time.sleep(keydelay)

def type_text(s, client2=None):
    global client
    if client2: client = client2
    for ch in s:
        typech(ch)
    time.sleep(0.2)

if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else 'help'
    wait = float(sys.argv[3]) if len(sys.argv) > 3 else 2.0
    client = get_client()
    client.timeout = 30
    try:
        if mode == 'click':
            client.mouseMove(int(sys.argv[2].split(',')[0]), int(sys.argv[2].split(',')[1]))
            client.mousePress(1); client.mouseRelease(1)
            time.sleep(wait)
        elif mode == 'type':
            type_text(sys.argv[2])
            time.sleep(wait)
        elif mode == 'key':
            client.keyPress(sys.argv[2])
            time.sleep(wait)
        elif mode == 'capture':
            client.captureScreen(sys.argv[2] if len(sys.argv) > 2 else 'screen.png')
            time.sleep(1)
        elif mode == 'serve':
            # Simple HTTP control server
            from http.server import HTTPServer, BaseHTTPRequestHandler
            import urllib.parse
            class Handler(BaseHTTPRequestHandler):
                def do_GET(self):
                    params = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                    cmd = params.get('cmd', [''])[0]
                    try:
                        if cmd.startswith('click '):
                            x, y = cmd.split()[1:3]
                            client.mouseMove(int(x), int(y))
                            client.mousePress(1); client.mouseRelease(1)
                            result = 'ok'
                        elif cmd.startswith('type '):
                            type_text(cmd[5:])
                            result = 'ok'
                        elif cmd.startswith('key '):
                            client.keyPress(cmd[4:])
                            result = 'ok'
                        elif cmd.startswith('capture '):
                            client.captureScreen(cmd[8:])
                            result = 'ok'
                        elif cmd == 'screenshot':
                            client.captureScreen('/tmp/screenshot.png')
                            result = 'ok'
                        else:
                            result = 'unknown'
                    except Exception as e:
                        result = f'error: {e}'
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/plain')
                    self.end_headers()
                    self.wfile.write(result.encode())
                def log_message(self, *args):
                    pass
            server = HTTPServer(('0.0.0.0', 9999), Handler)
            print('serving on 9999')
            server.serve_forever()
    finally:
        client.close()
