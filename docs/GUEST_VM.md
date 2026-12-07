# Windows guest: Docker + VNC control setup

How the disposable Windows VM used for the flash was built and driven.
Everything runs on the Linux host; no RDP, no cloud.

## The VM container

`dockurr/windows` gives a Windows 11 VM in a container with KVM, a
noVNC web UI and an SMB share. Our instance:

```bash
docker run -d --name fiio-win \
  -e RAM_SIZE=12G -e CPU_CORES=6 \
  -e ARGUMENTS="-device qemu-xhci,id=xhci2 -device usb-host,vendorid=0x0a12,productid=0x4010" \
  -p 8006:8006 -p 13389:3389 \
  --device /dev/kvm \
  dockurr/windows
```

- Web VNC (browser): http://localhost:8006
- Guest disk persists at the container volume `/storage/data.img`
- `ARGUMENTS` passes extra QEMU devices. Note: passing a USB **hub**
  through `-device usb-host` does not work (Windows never creates a
  devnode); the children are brought over with USB/IP instead — see
  README.md.

### VNC access from tooling

QEMU listens on `0.0.0.0:5900` **inside the container's network
namespace**. To reach it from another container, share the namespace:

```bash
docker run -d --name fiio-vnc --network=container:fiio-win fiio-vnc sleep infinity
```

`fiio-vnc` is python:3.12-slim plus `vncdotool` and `pillow`. Inside
that container the guest desktop is `127.0.0.1::5900`.

**Recreate the helper container after every `fiio-win` restart** —
network namespaces are recreated with the container.

## Driving the guest with vncdotool

Scripts in `guest/` (copy them into the helper container with
`docker cp`):

| script | purpose |
|---|---|
| `click.py X Y` | move + click at screen coords |
| `keys.py` | open an elevated cmd (Ctrl-Esc → type "cmd" → Ctrl-Shift-Enter) |
| `run_bat.py "<text>" [wait]` | type a full command line and press Enter |
| `doit.py capture out.png` | screendump to a file |
| `just_cap.py` | quick screenshot to /tmp/s7.png |

Typical loop — type, wait, screenshot, `docker cp` the png out, read it:

```bash
docker exec fiio-vnc bash -c "cd /tmp && python3 run_bat.py 'dir C:\tools' 8"
docker exec fiio-vnc bash -c "cd /tmp && python3 just_cap.py"
docker cp fiio-vnc:/tmp/s7.png ./screen.png
```

Screenshots are how you read output; VNC has no clipboard-path. The
faster alternative for long output is redirecting to a file and typing
`type file.txt` in chunks, or `more`.

### Keyboard quirks that will bite you

- **vncdotool API**: use `mouseDown(1)`/`mouseUp(1)` — there is no
  `mouseRelease()`. Chords need explicit `keyDown`/`keyUp` pairs;
  `keyPress("ctrl+esc")` raises `TypeError`.
- **Backslash needs no Shift** on the US layout. Sending
  Shift+backslash produces `|`.
- **Windows Terminal sometimes swallows the first Enter** after a
  command — press Enter twice and screenshot after a delay.
- `run_bat.py`'s `typech()` handles shifted characters explicitly
  (keyDown shift → keyPress base → keyUp shift) because QEMU's VNC
  drops implicit shift state on some characters.
- Never use RDP/Xwayland to control the guest: the host keyboard leaks
  into the guest (host lock-screen password ended up typed into a guest
  cmd once). vncdotool only.

## QEMU monitor

The monitor socket is `/run/shm/monitor.sock` inside the `fiio-win`
container:

```bash
docker exec fiio-win bash -c "echo 'info usb' | nc -U /run/shm/monitor.sock"
docker exec fiio-win bash -c "echo 'info pci' | nc -U /run/shm/monitor.sock"
```

`info usb` shows which host devices QEMU grabbed; `info pci` shows the
PCI view. Screendumps via the monitor (`screendump file.ppm`) land
inside the container — `docker cp` them out.

## File transfer into the guest

Two working channels; pick per situation:

1. **dockur SMB share** (best for small files, VM running): the
   container's `/tmp/smb` maps to a Windows share — on the guest it is
   `\\host.lan\Data` (the dockur "Shared" folder on the desktop).
   ```bash
   docker cp file.txt fiio-win:/tmp/smb/
   ```
2. **Offline NTFS mount** (reliable for anything, VM stopped):
   ```bash
   docker stop fiio-win
   sudo losetup -fP /path/to/data.img        # creates loopXp3 (C:)
   sudo mount -t ntfs-3g /dev/loopXp3 /mnt/win11c
   cp files /mnt/win11c/Users/<user>/
   sudo umount /mnt/win11c && sudo losetup -d /dev/loopX
   docker start fiio-win
   ```
   Find the right partition with `lsblk /dev/loopX`. Never leave the
   image mounted while the VM runs.

## USB/IP inside the guest

Install usbip-win (UDE build) once — `usbip.exe install` from
elevated cmd; its test certificate must be in the local-machine
Root + TrustedPublisher stores and test signing on
(`bcdedit /set testsigning on`, reboot). Then, after every VM boot
**and** every time the host-side daemon restarts:

```bat
cd C:\Users\<user>\usbip-win
usbip.exe attach -r <linux-host-ip> -b 3-10.2
usbip.exe attach -r <linux-host-ip> -b 3-10.1
usbip.exe port
```

`usbip.exe port` showing `<Device in Use>` means the sessions are
alive. `already used bus id` means attach twice; `Device not found`
on the Linux side means the device is not bound to usbip-host —
re-run `usbip bind -b <busid>` there.

After a flash the device re-enumerates with a new PID and the USB/IP
sessions die: detach on the host (`usbip detach -p N`), unbind
usbip-host from the busids, and the device returns to Linux.
