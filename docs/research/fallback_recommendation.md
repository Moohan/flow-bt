# Research — Fallback recommendation for the history download blocker (Path 3)

**Role:** Coder (recommendation only). **Status:** complete.
**Basis:** All findings on disk — capture-analysis-2.md, auth_structure_analysis.md,
pairing_path_assessment.md, overnight-20261110.md, R3/R4 handoffs, TASKS.md.

## Problem statement (recap)

History download does not flow with the static AUTH_KEY on this device. The phone app
bonds with the sensor (encrypted connection), while our probes connect unencrypted.
The btsnoop capture shows per-session 8-byte AUTH writes (not the static key), but the
recorder truncated each AUTH record by exactly 4 bytes — the full per-session AUTH value
is unrecoverable from the existing capture. History trigger is confirmed as `0x06` to
COMMAND (already implemented in `constants.py`/`client.py`), but with static AUTH_KEY
the overnight Experiment B produced only a command ack (`01 06 02`), no history DATA.

## Evaluation of fallback options

### Option (a): Fresh phone capture via adb

**What James does:** Reattaches the phone via USB, starts an adb btsnoop/HCI capture
*before* the phone app opens, runs a full history download in the app, then pulls the
capture and verifies record integrity for the AUTH writes.

**Pros:**
- Recovers the full 8-byte per-session AUTH value (the root cause of the history block)
- Shows whether pairing/encryption is required (phone app bonds; capture would show
  pairing/encrypted-LL events if present)
- Shows the exact command sequence the app uses for history (trigger, subscription,
  termination, any delete/ack)
- The phone already knows how to talk to this sensor; this is ground truth

**Cons:**
- Requires James to reattach the phone via USB and run adb
- Must verify record integrity this time (the previous capture truncated AUTH records)
- Need to confirm the adb capture doesn't truncate L2CAP payloads like the btsnoop did

**Effort estimate:** Low–medium (James already has the phone; adb btsnoop capture is
a known procedure). ~30–60 min of James's time plus analysis.

**Likelihood of answering the history question:** HIGH — directly addresses the
missing per-session AUTH value and confirms the encrypted-connection hypothesis.

### Option (b): RPi online with dongle swapped over for Linux comparison

**What James does:** Prepares an RPi, swaps the Bluetooth dongle from this Windows PC
to the RPi, installs bleak, and runs a history probe on Linux.

**Pros:**
- Independent platform comparison (Linux vs Windows/WinRT bleak backend)
- Could reveal backend-specific pairing/auth behavior

**Cons:**
- Hardware constraints: "the sensor is far from the optiplex and the optiplex currently
  has NO bluetooth dongle (the dongle was moved to this PC). The bluetooth dongle must
  stay in this PC." — swapping the dongle means this PC loses BLE capability.
- Requires James to prepare the RPi (install OS, bleak, dependencies) — significant
  setup effort.
- The sensor is physically near this Windows PC; moving the dongle to an RPi may put
  it out of range of the sensor.
- Does NOT address the root cause (missing per-session AUTH value); Linux vs Windows
  is orthogonal to the auth problem.

**Effort estimate:** High (RPi prep + dongle swap + potential range issues).

**Likelihood of answering the history question:** LOW — doesn't address the auth
blocker; adds platform variables without solving the missing per-session key.

## Recommendation

**Pursue option (a): fresh phone capture via adb.** This is the fastest path to
answering the history question because:

1. The root cause is the missing per-session 8-byte AUTH value — only a fresh capture
   started before the phone app opens can recover it (the existing btsnoop truncated
   4 of 8 bytes per session).
2. The phone app already bonds with the sensor; the capture will show whether pairing/
   encryption is required for history, resolving Path 1's hypothesis empirically.
3. Effort is low–medium compared to option (b), which requires RPi prep, dongle swap,
   and risks range issues.

**Sequencing:**
1. First, James should try `await client.pair()` on this Windows PC with the dongle
   (path 1) — low effort, quick to rule in/out pairing as the issue.
2. If pairing alone doesn't unlock history, do the fresh phone capture via adb
   (option a) to recover the full per-session AUTH value.
3. Only consider option (b) if (a) fails AND a Linux-vs-Windows discrepancy is
   suspected — but this is unlikely to be the root cause.

**Do NOT pursue:** Option (b) as the primary path. It is high effort, low likelihood,
and the dongle constraint (must stay on this PC) works against it.

## Files

- `docs/research/capture-analysis-2.md` — AUTH is per-session, history trigger = 0x06
- `docs/research/auth_structure_analysis.md` — 4/8 bytes captured per session, truncated
- `docs/research/pairing_path_assessment.md` — bleak pair() API assessment
- `docs/handoffs/overnight-20261110.md` — Experiment B result (static AUTH_KEY silent)
- No MACs or secrets in committed files.