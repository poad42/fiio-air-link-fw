#!/bin/bash
# Build usbip userspace tools (client + daemon) from kernel source.
# Also applies a one-line fix: stock usbip bind refuses hub-class devices
# (unbind_other() bails out with UNBIND_ST_FAILED on bDeviceClass 09).
#
# Needs: kernel source tree (any >= 5.x), gcc, make, libudev-dev, libpthread
# Output: ./usbip  ./usbipd
set -e
KSRC="${1:-}"
[ -z "$KSRC" ] && { echo "usage: $0 /path/to/linux-source/tools/usb/usbip"; exit 1; }

WORK=$(mktemp -d)
cp -r "$KSRC" "$WORK/usbip-src"
cd "$WORK/usbip-src"

# hub-class devices: skip unbind instead of failing (server side patch lives
# in the kernel module; this one fixes the userspace bind helper)
python3 - <<'PY'
src = open('src/usbip_bind.c').read()
old = '''\tif (!strncmp(bDevClass, "09", strlen(bDevClass))) {
\t\tdbg("skip unbinding of hub");
\t\tgoto err_close_busid_dev;
\t}'''
assert old in src, 'hub check not found; source layout changed'
src = src.replace(old, '')
open('src/usbip_bind.c','w').write(src)
print('removed hub-class early-fail from unbind_other()')
PY

gcc -DUSBIP_VERSION=0x111 -DPACKAGE_STRING='"usbip 2.0"' \
    -o usbip  src/usbip.c src/usbip_network.c src/usbip_attach.c \
    src/usbip_detach.c src/usbip_list.c src/usbip_bind.c src/usbip_unbind.c \
    src/usbip_port.c src/utils.c libsrc/*.c -Ilibsrc -Isrc -lpthread -ludev

gcc -DUSBIP_VERSION=0x111 -DPACKAGE_STRING='"usbip 2.0"' \
    -o usbipd src/usbipd.c src/usbip_network.c src/usbip_detach.c src/utils.c \
    libsrc/*.c -Ilibsrc -Isrc -lpthread -ludev

mkdir -p "$OLDPWD/usbip-bin"
mv usbip usbipd "$OLDPWD/usbip-bin/"
echo "built: $OLDPWD/usbip-bin/{usbip,usbipd}"
