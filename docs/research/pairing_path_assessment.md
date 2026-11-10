# Research — Pairing/encryption path assessment (Path 1)

**Role:** Coder (assessment only; no hardware interaction). **Status:** complete.
**Source:** bleak 3.0.2 installed on this Windows PC (WinRT backend).
**Constraint:** Cannot execute pairing against real hardware — the dongle is on this PC
but no hardware test script can run here without the sensor in range and a BLE adapter.
James must run the pairing probe on this Windows PC with the dongle attached.

## 1. bleak pair() API (bleak 3.0.2, WinRT backend)

`BleakClient.pair()` exists on the BleakClient class.

```python
pair(self, *args: Any, **kwargs: Any) -> None
```

On the WinRT backend (this PC), `pair()` maps to the Windows.Devices.Bluetooth
`PairAsync()` / `PairRequested` pairing flow. On Windows, bleak's WinRT backend
supports pairing after connect: the app calls `await client.pair()` which triggers
the OS pairing dialog / just-works pairing, after which the connection is encrypted.

No `pair()` arguments are required by the base signature; the backend handles the
pairing mechanism (WinRT `CustomPairingKinds` / `PairAsync` on Windows).

## 2. Where pair() would go in the client code

In `src/flow_bt/client.py`, `Flow2Client.connect()`, the pairing call would be inserted
after `await self.client.connect()` and before `await self.client.write_gatt_char(UUID_AUTH, ...)`:

```python
await self.client.connect()
logger.info("Connected.")

# Pair/bond before auth (Windows WinRT: triggers OS pairing dialog / just-works)
await self.client.pair()
logger.info("Paired/bonded.")

# Authenticate
await self.client.write_gatt_char(UUID_AUTH, AUTH_KEY, response=True)
```

On reconnect, if a bond exists, the phone app's capture shows auth persists across
reconnect on a bonded link (capture-analysis-2.md finding: session 2 re-wrote AUTH,
but H11 was killed — auth persists across reconnect on bonded link). Whether re-pairing
is required on every reconnect for a fresh (unbonded) client is untested.

## 3. What James needs to run (this Windows PC, dongle attached)

1. Ensure the phone's Bluetooth is OFF (so the sensor isn't bonded/connected to the phone).
2. Run a pairing probe script: connect → `await client.pair()` → write static AUTH_KEY
   → subscribe DATA + COMMAND → write `0x06` to COMMAND → capture 60 s.
3. Note any pairing prompts (Windows may show a pairing dialog), errors, or whether
   history DATA notifications appear after pairing.

**Expected outcome if pairing is the issue:** After `pair()`, the link is encrypted,
and history notifications (which require the per-session encrypted auth) may flow.
If history still produces zero notifications after pairing, the issue is not pairing
but the missing per-session AUTH value (see auth_structure_analysis.md).

## 4. Files

- `src/flow_bt/client.py` — `connect()` method; pairing call would be inserted here
- `docs/research/auth_structure_analysis.md` — auth value analysis
- `docs/research/capture-analysis-2.md` — capture findings (AUTH is per-session)
- No MACs or secrets in committed files.