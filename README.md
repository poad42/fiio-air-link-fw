# FiiO Air Link firmware update from Linux

Firmware-upgrade path for the FiiO Air Link USB Bluetooth audio dongle
(Qualcomm QCC5181) that runs entirely on Linux. No Windows host needed:
a disposable Windows VM provides only the signed Qualcomm flash driver,
while the device itself is transported to it over USB/IP.

Result achieved with this repo: firmware 1.4.0 → 2.2.0
(`AirLink_V220.xuv`, MultiProgCmd reports `dev0 PASS` in 32 s).

## How it works

The dongle is a compound device behind a CSR debug hub:

```
host bus
 └─ 0a12:4010  CSR hub (Mpow headset in charge cradle)
     ├─ 2972:0158  FiiO Air Link app core (HID + USB audio)
     └─ 0a12:4000  CSR debug interface  ← the USBDBG channel
```

The Qualcomm flash stack (QCC USBDBG Installer) talks to the chip's
curator core through the debug interface: `UsbDebug.sys` → `HifSocket` →
`hydra.sys` → `hydra_ptap` (PTAP bus) → `Transports.dll`. The chip
enumerates on the hydra bus as `HYDRA\PRO_xx&CLS_xx...` children once
the debug interface is up.

The Linux side exports the two child devices (never the hub) over USB/IP
to a Windows VM, where the signed Qualcomm drivers bind and the CLI
flasher runs.

## Why not the obvious paths

- **QEMU `-device usb-host` on the hub**: QEMU cannot pass a hub with
  devices behind it — the hub shows up at 1.5 Mb/s in the monitor but
  Windows never creates a devnode.
- **Wine**: HidDfuCmd never sees real USB devices.
- **App-level OTA (the .bin)**: transfers complete, but the 1.4.0
  firmware rejects 2.2.0/2.3.0 images with
  `UPGRADE_HOST_ERROR_OEM_VALIDATION_FAILED_FOOTER` (0x3d) —
  hardware-enforced OEM signature check in the bootloader.
- **PCI passthrough of the whole xHCI controller**: works, but the
  controller has no FLR/PM reset; returning it to the host needs a full
  PCI remove/rescan cycle, and the GUI flasher still fails on the chip's
  anti-replay step.

## Recipe

### Linux host

1. Build patched USB/IP tools (client + daemon) — see
   `tools/build_usbip_userspace.sh`. The userspace fix removes the
   hub-class early-fail in `unbind_other()`.
2. Patch the `usbip-host` kernel module to allow hub devices at all
   (needed if you ever want to export a hub; the children work with the
   stock module) — see `patches/patch_usbip_host_module.py`.
3. Export the children and start the daemon:

```bash
sudo usbip bind -b 3-10.1        # FiiO app core
sudo usbip bind -b 3-10.2        # CSR debug interface (USBDBG)
sudo usbipd -d                   # listens on tcp/3240
```

Bus IDs vary; find yours with `lsusb -t` / `usbip list -l`.

### Windows VM

Any Windows 10/11 VM with usbip-win (cezanne 0.3.6-dev UDE build) and
the QCC USBDBG Installer contents:

```bat
usbip.exe attach -r <linux-host> -b 3-10.2
usbip.exe attach -r <linux-host> -b 3-10.1

pnputil /add-driver <installer>\drivers\inn\app\Win10\x64\UsbDebug.inf /install
```

Once the debug interface is bound, the chip appears on the hydra bus
(`pnputil /enum-devices` shows `HYDRA\PRO_02...CLASS_0108` etc.).

### Flash

```bat
cd C:\fw
C:\tools\MultiProgCmd.exe AirLink_V220.xuv -trans USBDBG -verify
```

Image file is a **positional** argument. Expect:

```
Number of USBDBG transports / devices found = 1
Programming = Progress = 100%
PASS: Successfully programmed all devices:
    dev0 PASS
```

The dongle re-enumerates with a new PID (`2972:0158` → `2972:4033`) and
comes up as a working USB audio device. Optional: pair it with a phone
running FiiO Control ≥ 4.6.0 and let the app OTA it to 2.3.0.

## Repo layout

| Path | What |
|---|---|
| `tools/build_usbip_userspace.sh` | compile usbip/usbipd from kernel source with the hub-bind fix |
| `patches/patch_usbip_host_module.py` | binary-patch usbip-host.ko to allow hub export |
| `tools/decode_usbip.py` | pcap decoder for USB/IP sessions (48-byte record format) |
| `scripts/fiio_probe.py` | vendor-HID probe for the 1.4.0 personality (version/name query) |
| `scripts/ota_client.py` | app-level OTA client — kept as protocol documentation |
| `scripts/hydra_isp.py` | Hydra ISP protocol probe (PDU builder from HydProtocols.dll RE) |
| `guest/` | Windows guest helpers (VNC control scripts used for the VM) |
| `docs/PROTOCOL.md` | reverse-engineered protocol notes |
| `docs/GUEST_VM.md` | Windows VM (dockurr/windows) + VNC control + file transfer |
| `docs/HOST_OPS.md` | Linux host USB/IP operations cheat sheet |

## Notes

- All Qualcomm binaries (drivers, tools, firmware) must be obtained from
  FiiO's own distribution; this repo contains none of them and no
  disassemblies.
- The `.bin` OTA path is documented in `scripts/ota_client.py` for
  completeness; it cannot update past 1.4.0 due to the OEM signature
  enforcement described above.
