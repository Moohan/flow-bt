# Research — R3 premise check: is capture connection 0x0040 the Flow?

**Status:** complete — verdict: **0x0040 cannot be confirmed as the Flow from this capture.**
**Role:** Researcher. **No hardware interaction performed.** All claims derived from `research/captures/plume_app_sync_20261105.pcapng` via tshark and from `tests/fixtures/gatt_table.hex` (R1 dump).

## Question

The plan to open a second concurrent `BleakClient` assumes capture connection handle `0x0040` (writes to `0x0020`, notifications on `0x001d`) is the Flow 2 sensor. Before writing any two-connection code: does the evidence support this, or could `0x0040` be a different device (e.g. the vendor service `0000fe59` or the battery region)?

## (a) Do bulk handles map to vendor service 0000fe59 or battery region?

### GATT dump reference (tests/fixtures/gatt_table.hex, R1 — verified from real hardware)

| Handle | UUID | Service | Properties |
|--------|------|---------|------------|
| 27 | SERVICE 0000fe59 | Vendor service | — |
| 28 | CHAR 8ec90003-… | Vendor service CHAR | write,indicate |
| 30 | DESC 00002902 | Vendor service CCCD | — |
| 31 | SERVICE 0000180f | Battery Service | — |
| 32 | CHAR 00002a19 | Battery Level | notify,read |
| 34 | DESC 00002902 | Battery CCCD | — |
| 35 | SERVICE 30390100 | Flow custom service | — |
| 36 | CHAR 30390101 | COMMAND | write,indicate |
| 38 | DESC 00002902 | COMMAND CCCD | — |
| 39 | CHAR 30390102 | DATA | notify |
| 41 | DESC 00002902 | DATA CCCD | — |

### Capture handles on connection 0x0040 ("bulk")

Per capture-analysis.md §1 and §3:
- `0x0018` / `0x001d` — slow 3-byte telemetry (t=4.08–154.1 s)
- `0x0020` — phone Write Commands (`0x52`) pacing history bulk (e.g. `d6 29 00` frame 740)
- `0x001d` — device notifications (`0x1b`) streaming history records (e.g. `da 98 00` frame 742)

### Handle comparison

| Capture handle (0x0040) | Decimal | Nearest GATT dump handle(s) | Region |
|-------------------------|---------|----------------------------|--------|
| `0x0018` | 24 | — | Inside Device Information (handles 14–26) |
| `0x001d` | 29 | Vendor CHAR=28, Vendor CCCD=30 | Between vendor CHAR and its CCCD |
| `0x0020` | 32 | Battery CHAR=32 | Battery Level characteristic |

The 3039xx Flow service characteristics are at dump handles 36–41 (capture values +1: 37–40 on connection `0x0042`). The bulk connection handles (24, 29, 32) fall in the **vendor service / battery region**, not in the Flow custom-service region. Notably, `0x0020` = 32 decimal exactly matches the Battery Level characteristic handle (32) in the dump — not a Flow characteristic.

**Conclusion for (a):** The bulk handles do **not** map to the Flow's 3039xx service characteristics. They fall in the vendor service (`0000fe59`) / battery region instead. This is consistent with `0x0040` being a **different device** (or at least not provably the Flow).

Note: capture handles are capture-specific (the dump was a different session), but the fact that `0x0040`'s handles cluster around vendor/battery handles while `0x0042`'s handles cluster around the Flow service (+1 offset: COMMAND 0x0025 vs 36, DATA 0x0028 vs 39) strongly suggests `0x0040` is **not** the Flow custom service.

## (b) HCI events identifying the device on connection 0x0040

Per capture-analysis.md §1 (line 50): **"The capture starts mid-session. Frame 1 (t=0.000) is a Handle Value Confirmation (0x1e) on `0x0025`. There are **no** connection, authentication, subscription, or pairing frames in the capture: connect → AUTH write → DATA/COMMAND CCCD enable all happened before t=0 and are not observable here."**

This means:
- **No LE Connection Complete** for `0x0040` (or `0x0042`) — both connections were already established before the capture started.
- **No disconnect event** for `0x0040`.
- **No remote version info** for `0x0040`.
- **No BD_ADDR correlation** possible — the capture does not carry address-per-connection data that ties `0x0040` to the Flow's address.

The only connection-level event in the entire capture is the **LE Enhanced Connection Complete on `0x0042` at frame 1057 (t=194.02 s)** — the reconnect of the control connection. There is no equivalent event for `0x0040`.

**Conclusion for (b):** There are **zero HCI events** identifying the device on connection `0x0040` in this capture. The interpretation of `0x0040` as the Flow's history-bulk connection is marked **[SPECULATION]** in capture-analysis.md §9: "consistent with the traffic but not provable from an HCI capture without BD_ADDR correlation (alternative: a second device in range)."

## Verdict

| Question | Answer |
|----------|--------|
| Does `0x0040` map to Flow 3039xx characteristics? | **No** — handles (24/29/32) fall in vendor/battery region, not Flow service region |
| Are there HCI events identifying `0x0040` as the Flow? | **No** — capture starts mid-session; no connection/version/disconnect events for `0x0040` |
| Can `0x0040` be confirmed as the Flow? | **No** — explicitly [SPECULATION] in capture-analysis.md §9 |

**Verdict: 0x0040 CANNOT be confirmed as the Flow from this capture.**

## Correct next step (per user instruction)

Do **not** write two-connection client code. The correct next step is:

> A fresh phone capture started **before the app opens**, with the history download allowed to finish, recorded with BD_ADDR correlation so each connection handle can be tied to a specific device address. Only then can it be determined whether history bulk truly requires a second concurrent connection to the Flow, and whether that connection is to the Flow or to another device.

## Frame numbers referenced

| Frame | Time | Connection | Event | Relevance |
|-------|------|------------|-------|-----------|
| 1 | 0.000 | 0x0042 | Handle Value Confirmation (0x1e) on 0x0025 | Capture starts mid-session; no connection events for either conn |
| 740 | 141.896 | 0x0040 | Write Command `d6 29 00` on 0x0020 | First history bulk event on 0x0040 |
| 742 | 142.236 | 0x0040 | Notification `da 98 00` on 0x001d | First history bulk record on 0x0040 |
| 1057 | 194.02 | 0x0042 | LE Enhanced Connection Complete | Only connection event in capture — on 0x0042, not 0x0040 |
| 1068/1077 | 194.04/194.06 | 0x0042 | MTU exchange (247/517) | Only MTU exchange — on 0x0042, none on 0x0040 |
| 1747 | 255.94 | 0x0040 | Write Command `d5 6d 00` on 0x0020 | Last event in capture, mid-transfer |