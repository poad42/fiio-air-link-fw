# Linux host: USB/IP operations cheat sheet

Assumes the patched/compiled tools from `tools/build_usbip_userspace.sh`
and (optionally) the kernel module patch from
`patches/patch_usbip_host_module.py`.

## Daemon

```bash
sudo ./usbipd -d                    # foreground, verbose
sudo ./usbipd -D                    # daemonize; must run as root
ss -tln | grep 3240                 # verify listening
```

The daemon exports whatever devices are bound to the `usbip-host`
driver at query time. If the export list looks stale, restart the
daemon after (re)binding.

## Binding devices

```bash
sudo ./usbip bind -b 3-10.2         # writes the busid into the
                                    # usbip-host match_busid table and
                                    # claims the device's interfaces
./usbip list -r 127.0.0.1           # verify it is exportable
```

Unbinding (returns the device to the normal kernel drivers):

```bash
sudo ./usbip unbind -b 3-10.2       # or: echo <busid> > .../usbip-host/unbind
```

Stale entries in the match_busid table (e.g. for devices that dropped
off the bus) make `bind` fail with odd errors. Inspect and repair:

```bash
cat /sys/bus/usb/drivers/usbip-host/match_busid
echo "add 3-10.2" > /sys/bus/usb/drivers/usbip-host/match_busid   # or del
```

## Attaching from a client

```bash
./usbip attach -r <server> -b 3-10.2
./usbip port                        # list attached
sudo ./usbip detach -p 0            # port number from ./usbip port output
```

## Failure modes

| symptom | cause | fix |
|---|---|---|
| `Device or resource busy` on bind | another driver owns the device/interfaces | unbind the owning driver first (usbhid, snd-usb-audio, ...) |
| `could not unbind driver from device` (hub) | stock userspace refuses hubs | use the patched build (`tools/build_usbip_userspace.sh`) |
| `attach ... Device not found` | daemon's export list stale | restart usbipd; re-run bind |
| `import device` error on attach | export list raced; retry once | usually succeeds on the second try |
| session dies when the device resets | expected: reset breaks the USB/IP session | re-attach after the reset |

## Kernel module patch

Only needed to export hubs (children work with the stock module):

```bash
zstd -d -c usbip-host.ko.zst > usbip-host.ko
python3 patches/patch_usbip_host_module.py usbip-host.ko
sudo cp usbip-host-hubpatched.ko /lib/modules/$(uname -r)/updates/usbip-host.ko
sudo depmod -a && sudo modprobe -r usbip_host && sudo modprobe usbip_host
```

Verify the patch is live: `objdump -d /lib/modules/$(uname -r)/updates/usbip-host.ko | grep -c "cmpb.*\\$0x9"` should print 0.

## Restoring devices to the host

```bash
for p in $(ls /sys/bus/usb/drivers/usbip-host/ | grep '^[0-9]'); do
    echo $p | sudo tee /sys/bus/usb/drivers/usbip-host/unbind
done
```

The device then re-binds to its normal drivers (usbhid, snd-usb-audio,
...). Clear leftover match_busid entries the same way (`del <busid>`).
