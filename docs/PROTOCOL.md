# Reverse-engineered protocol notes — FiiO Air Link (QCC5181)

Everything below was derived from USB traffic captures and from
observing the vendor tools' behavior. No vendor code is reproduced.

## Device personalities

| fw | USB ID | bcdDevice | interfaces |
|---|---|---|---|
| 1.4.0 | 2972:0158 | 31.14 | 2x HID (vendor) + 2x audio |
| 2.2.0 | 2972:4033 | 31.55 | 2x HID + 3x audio |

## Legacy vendor HID framing (fw 1.4.0)

Carrier: HID report 7 (446 B) on interface 0/1.

```
request:  [ff][03][00][len][00][1d][00][cmd][payload...]
response: [len][ff][03][00][seq][00][1d][01][cmd][data...]
```

- version query: cmd `00` sub `05` → ASCII version in reply
- local name: cmd `30` sub `00` → ASCII device name
- reboot (clears failed-OTA state): feature `24` cmd `7a`
- a padding byte after the length is required

## App-level OTA protocol (the .bin path)

Carrier: feature report 3 (62 B) `[len=1+n][msg][payload]` via
`ioctl(HIDIOCSFEATURE)`, output report 5 (254 B)
`[len=3+n][cmd_id][len_hi][len_lo][payload]`, interrupt IN carries
responses with `msg_id` at index 2.

`cmd_id(t) = abs(t - 33)` (ids > 128 halve).

| message | REQ | CFM |
|---|---|---|
| CONN | 2 | – |
| SYNC | 52 | 20 |
| START | 34 | 2 |
| STARTDATA | 54 | – |
| DATA | 37 | 3 (DATA_BYTES_CFM) |
| XFER_COMPLETE | 11 | 45 |
| PROCEED_COMMIT | 47 | – |
| COMMIT | 49 | 15 |
| COMPLETE | 18 | – |
| ERRWARN | 17 | – |
| CSR_VALID | 55 | 23 |
| VERSION | 58 | 26 |

Chunk size 249 B, credit-based. Full 1,232,404-byte transfer completes;
the 1.4.0 firmware then rejects 2.2.x images with
`ERRWARN 0x3d = UPGRADE_HOST_ERROR_OEM_VALIDATION_FAILED_FOOTER`.
Skipping validation (PROCEED_COMMIT without CSR_VALID) and stripping the
trailer both still fail — the bootloader enforces the check.

HidDfu.dll error enum (position 61 = 0x3d):

```
... SFS_VALIDATION_FAILED, OEM_VALIDATION_FAILED_DEPRECATED, UPDATE_FAILED,
APP_NOT_READY, LOADER_ERROR, UNEXPECTED_LOADER_MSG, MISSING_LOADER_MSG,
BATTERY_LOW, INVALID_SYNC_ID, IN_ERROR_STATE, NO_MEMORY, SQIF_ERASE,
BAD_LENGTH_PARTITION_PARSE, BAD_LENGTH_TOO_SHORT, BAD_LENGTH_UPGRADE_HEADER,
BAD_LENGTH_PARTITION_HEADER, ..., OEM_VALIDATION_FAILED_FOOTER (61),
OEM_VALIDATION_FAILED_MEMORY (62)
```

## Hydra ISP protocol (HydProtocols.dll)

PDU request/response ids:

```
MEM_WRITE_WIN   0x00/01     MEM_READ_WIN     0x02/03
MEM_READ_REG    0x07/-      HALT_SUBSYS      0x08/09
EEPROM_INIT     0x0a/0b     EEPROM_GET_SIZE  0x0c/0d
EEPROM_READ     0x0e/0f     EEPROM_WRITE     0x10/11
JANITOR_WRITE   0x13/14     JANITOR_READ     0x15/16
FILE_MOUNT      0x17/18     FILE_UNMOUNT     0x19/-
SIFLASH_CRC     0x20/21     CHIP_CRC         0x22/23
SIFLASH_READ    0x24/25     SIFLASH_WRITE    0x26/27
SECTOR_ERASE    0x28/29     ERASE            0x2a/2b
EFUSE_WRITE     0x2e/2f     REBOOT_CURATOR   0x30/-
VECTOR_INJECT   0x31/32     BATCH            0x33/-
MEM_READ_REG_X  0x35/-      DECRYPT_VERIFY   0x36/37
SECURE_PROVISION 0x38/39    IDENTIFY32       0x3a/3b
ANTI_REPLAY     0x3c..0x3f
```

- IDENTIFY_REQ = `[1e][nibbles][00][00]`
- WRITE_REQ = `[26 LE][u16 wordcount<<9 | nibbles][u32 LE byteaddr][BE u16 payload words ≤128]`
- response = `[opcode@0][u16 BE len@2][result dword@4]`

## USBDBG debug interface (0a12:4000)

Bulk-ish vendor channel, EP01 OUT / EP1 IN, 64 B packets. Observed
frames:

- host OUT 12 B: `03 00 20 22 02 00 9a ff 00 00 10 00`
- host OUT 26 B BATCH: `03 00 20 22 33 00 06 00 02 00 f3 91 ...`
  (0x33 = BATCH opcode wrapping sub-PDUs)
- device IN 24 B: `03 00 10 00 3e 00 07 42 ...`
  (`3e` = ANTI_REPLAY-range PDU)

Chain on the host side: `UsbDebug.sys` → `HifSocket` → `hydra.sys` →
`hydra_ptap` → PTAP interface `{28b3fada-eccc-449d-95ee-77ccd059f5bf}`.
The QCC tools' `Transports.dll` enumerates that PTAP interface;
`PtTransport.dll` alternatively enumerates the hub-filter interface
`{f118943f-96b3-438e-a888-fe48dd65f651}` created by `USBHubFilter.sys`
when bound to the CSR hub (`USB\VID_0A12&PID_4010`).

## USB/IP wire format (usbip-win 0.3.6-dev client)

Every SUBMIT and RET record uses a 48-byte header:

- SUBMIT: classic 40-byte `usbip_cmd_submit` fields, then 8 extra bytes
  (setup packet for EP0 control, zeros otherwise), payload after
- RET: cmd=3 @0, seq @4, status (i32) @12, actual_length @24, payload @48
