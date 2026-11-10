# Research R1 — Flow 2 GATT table dump + auth verification

**Status:** complete (findings below), ready for review  
**Device under test:** Flow 2, advertised name `FLOW-00:43:A6`, BLE address `E4:3D:7F:05:7C:FA`  
**Script:** `research/gatt_dump.py` (reproducible; takes `<device_address>` as CLI arg — no MAC is hardcoded)  
**Fixture:** `tests/fixtures/gatt_table.hex` (one GATT table + notifications; no real MAC inside)

## Method

Ran `python research/gatt_dump.py <addr> 16` on real hardware with a Linux Bluetooth adapter + bleak. The script:
1. connects to the device,
2. dumps the full GATT table (services, characteristics, descriptors, properties),
3. writes the 8-byte AUTH_KEY (`a5 97 14 69 30 b0 13 03`) to the AUTH characteristic,
4. subscribes to DATA notifications and sends ACTIVATE (`0x02`) keep-alives every ~5 s,
5. records every notification (timestamp, size, hex, one per line) plus the GATT table to the fixture,
6. disconnects cleanly.

Capture window: 16 s, with ACTIVATE keep-alives at ~5 s intervals.

## Findings

### 1. Connection works
`BleakClient` connected and stayed connected for the full capture window, including repeated AUTH + ACTIVATE writes. Clean disconnect succeeded.

### 2. Full GATT table dumped (10 services)

Standard services observed:

```
SERVICE 00001800-... handle=1   (Generic Access)
  CHAR 00002a00-... handle=2 properties=read,write    (Device Name)
  CHAR 00002a01-... handle=4 properties=read          (Appearance)
  CHAR 00002a04-... handle=6 properties=read
  CHAR 00002aa6-... handle=8 properties=read
SERVICE 00001801-... handle=10  (Generic Attribute)
  CHAR 00002a05-... handle=11 properties=indicate     (Service Changed)
Custom services (base `30390000-4E55-4C10-9DCE-B654F35FDF99`):

```
SERVICE 30390100-... handle=35
  CHAR 30390101-... handle=36 properties=write,indicate   (COMMAND; matches UUID_COMMAND)
    DESC 00002902-... handle=38                           (CCCD)
  CHAR 30390102-... handle=39 properties=notify           (DATA; matches UUID_DATA)
    DESC 00002902-... handle=41                           (CCCD)
SERVICE 30390200-... handle=42
  CHAR 30390201-... handle=43 properties=read,write       (AUTH; matches UUID_AUTH)
SERVICE 30390300-... handle=45
  CHAR 30390311 ... write,indicate   (CCCD at 48)
  CHAR 30390313 ... write-without-response,write
  CHAR 30390301 ... read,write
  CHAR 30390303 ... read,write
  CHAR 30390304 ... read,write
SERVICE 30390400-... handle=57
  CHAR 30390401 ... read,write
  CHAR 30390402 ... read
SERVICE 30390500-... handle=62
  CHAR 30390501 ... notify,read   (CCCD 65)
  CHAR 30390502 ... notify,read   (CCCD 68)
  CHAR 30390511 ... notify,read,write  (CCCD 71)
  CHAR 30390512 ... notify,read,write  (CCCD 74)
```

- `UUID_AUTH = …0201` = read,write ✓ matches `constants.py`
- `UUID_COMMAND = …0101` = write,indicate ✓ matches `constants.py`
- `UUID_DATA = …0102` = notify ✓ matches `constants.py`
- Battery Level `0x2A19` = notify,read ✓ matches `constants.py`

> **Note:** Three additional custom services (`30390300`, `30390400`, `30390500`) with multiple read/write/notify characteristics are present on the real device but are **not** described in the existing `constants.py` / known facts. Their purpose is unknown (see UNKNOWNs).

Full fixture excerpt (first 8 lines):

```
# GATT TABLE DUMP
SERVICE 00001800-0000-1000-8000-00805f9b34fb handle=1
  CHAR 00002a00-0000-1000-8000-00805f9b34fb handle=2 properties=read,write
  CHAR 00002a01-0000-1000-8000-00805f9b34fb handle=4 properties=read
  CHAR 00002a04-0000-1000-8000-00805f9b34fb handle=6 properties=read
  CHAR 00002aa6-0000-1000-8000-00805f9b34fb handle=8 properties=read
```

### 3. Authentication verified
Writing AUTH_KEY `a5 97 14 69 30 b0 13 03` to `30390201` was **accepted** (write-with-response succeeded, `response=True`).

Console excerpt:
```
[+] AUTH_KEY written to 30390201-4E55-4C10-9DCE-B654F35FDF99 (response=True)
```

### 5. DATA notification path: subscribed, but **no data payloads observed**
Subscribing to DATA `30390102` (notify, CCCD handle 41) succeeded with no error, and keep-alives kept the link alive. However, **zero notifications** were received across two capture windows (12 s and 16 s).

Fixture notifications section:
```
--- NOTIFICATIONS ---

# Total notifications captured: 0
```

This means the notification *mechanism* (subscribe + CCCD write) works, but we could **not confirm** that the Flow 2 actually emits live DATA packets under these conditions.

## Confidence

- GATT table dump: **HIGH** — directly observed from the device, recorded verbatim in the fixture.
- AUTH write accepted: **HIGH** — write-with-response returned success.
- ACTIVATE keep-alive accepted: **HIGH** — repeated writes succeeded, link stayed up.
- DATA notifications "work": **LOW / UNCONFIRMED** — subscription succeeded but no payloads arrived; cannot determine whether live streaming works or whether the device was idle.

## UNKNOWNs (do not guess)

- Why no DATA notifications arrived: device may be idle (not measuring), may require a different command to start sensing/streaming, may stream only on motion/threshold, or may stream outside our capture windows. **Not determined.**
- Purpose of custom services `30390300`, `30390400`, `30390500` and their characteristics (not in `constants.py`). **Not determined.**
- Whether AUTH is session-only (re-auth on reconnect) or persists across bonds. **Not determined.**
- History record framing / end marker / MTU (deferred to R3). **Not determined.**
- nRF Connect cross-check: **not performed** — no nRF Connect / Android HCI snoop available in this headless environment; bleak scan + GATT dump is the sole ground truth.

## Files

- `research/gatt_dump.py` — rewritten from a skeleton into a complete, reproducible R1 script.
- `tests/fixtures/gatt_table.hex` — recorded GATT table + notification log (no real MAC inside).
- `docs/research/gatt-dump.md` — this document.

### 4. ACTIVATE keep-alive verified
Writing `0x02` to COMMAND `30390101` was accepted every ~5 s for the whole window; connection stayed up.

Console excerpt:
```
[+] Subscribed to DATA notifications 30390102-4E55-4C10-9DCE-B654F35FDF99
[+] ACTIVATE (0x02) keep-alive
[+] ACTIVATE (0x02) keep-alive
```

    DESC 00002902-... handle=13                         (CCCD)
SERVICE 0000180a-... handle=14  (Device Information)
  CHAR ...2a29/2a24/2a25/2a27/2a26/2a28 ... read
SERVICE 0000fe59-... handle=27  (vendor service)
  CHAR 8ec90003-... handle=28 properties=write,indicate
SERVICE 0000180f-... handle=31  (Battery Service)
  CHAR 00002a19-... handle=32 properties=notify,read  (Battery Level)
    DESC 00002902-... handle=34                         (CCCD)
```
