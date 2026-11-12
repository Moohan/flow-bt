## 1. Summary assessment

[EVIDENCE] The capture analysis is substantially sound, but the authentication model contains a significant interpretation error: AUTH bytes 0–3 are consistent with a complete little-endian Unix timestamp, rather than a 16-bit counter followed by an independent day constant. Across the 12 R7 samples, this timestamp precedes the PC mailbox read by 92–106 seconds. The proposed T0 therefore appears to absorb a systematic measurement delay.

[EVIDENCE] R10 establishes a successful history-download sequence. R11/R12 establish failed replays, but the probes omitted the successful app's `02 → 03` command preamble. They do not isolate authentication failure.

[SPECULATION] The leading explanations are incomplete session initialisation, timestamp freshness, and validation of the remaining AUTH bytes. None is established.

[SPECULATION] A lightweight timestamp-plus-check-value implementation is plausible. A cryptographic challenge-response protocol is possible but currently has little positive evidence.

Assessment: The next priority should be to establish a reproducible positive control and determine whether AUTH is actually required. The proposed counter-only forgery is useful, but a silent result would otherwise remain ambiguous.

## 2. Counter model review (Q1)

### 2.1 Arithmetic and interpretation

[EVIDENCE] The proposed equation is arithmetically consistent with the 12 R7 observations:

\\[ C\_{16}(t)=(t-1794310242)\bmod 65536 \\]

The reported residual range of −8 to +6 counts is reproduced. Unwrapping the 16-bit field across a genuine wrap is mathematically valid, provided the correct wrap count is known.

[EVIDENCE] However,

\\[ 1794310242=\texttt{0x6AF30062} \\]

The supposed epoch lies just 98 seconds after `0x6AF30000`, a natural boundary in Unix time. Combining AUTH bytes 0–3 as a little-endian unsigned 32-bit integer produces timestamps consistent with the observations.

| Source      | AUTH bytes 0–3 | Decoded Unix timestamp | Comparison                             |
| ----------- | -------------- | ---------------------- | -------------------------------------- |
| R7 cycle 1  | `c7 1e f3 6a`  | Nov 10, 13:40:23 UTC   | 101 s before PC read                   |
| R7 cycle 24 | `ba 26 f3 6a`  | Nov 10, 14:14:18 UTC   | 97 s before PC read                    |
| R10 write 1 | `6e 81 f3 6a`  | Nov 10, 20:41:18 UTC   | Wire-time comparison needed            |
| R10 write 2 | `ce 81 f3 6a`  | Nov 10, 20:42:54 UTC   | 96 s after previous embedded timestamp |
| R12 mailbox | `42 8b f4 6a`  | Nov 11, 15:35:30 UTC   | 1,070 s before PC read                 |

[EVIDENCE] Across all 12 R7 observations, the difference between the PC read timestamp and the decoded 32-bit timestamp is:

- Minimum: 92 s
- Median: 98 s
- Mean: 98.33 s
- Maximum: 106 s

[SPECULATION — HIGH CONFIDENCE] The four bytes encode a Unix timestamp, or a value directly derived from Unix time with a small fixed offset. This explains both the 1 Hz behaviour and the changing bytes 2–3 with one variable.

[EVIDENCE] The high 16 bits of a Unix timestamp advance every 65,536 seconds (18 h 12 min 16 s), independently of calendar-day boundaries. Specifically:

- `0x6AF3` begins November 10 at 11:29:04 UTC.
- `0x6AF4` begins November 11 at 05:41:20 UTC.
- `0x6AF5` begins November 11 at 23:53:36 UTC.

The observed `f1 6a → f3 6a → f4 6a` sequence fits this interpretation. The apparent day constant is therefore most likely a timestamp high word.

[SPECULATION] Consequently, the `T0` counter formula should be replaced, provisionally, with a full-timestamp model:

```
auth_time = int.from_bytes(auth[0:4], "little")
```

The correct method for generating its value remains to be established. The app may write its current Unix time, a deliberately offset time, or a time obtained from another clock.

### 2.2 Residuals and systematic error

[EVIDENCE] Recomputing the R7 regression with time centred on the first observation gives a slope of approximately 1.00078 counts/s, with a residual standard deviation of approximately 3.9 counts and a slope standard error of approximately 0.00168 counts/s.

The apparent 0.08% rate excess is smaller than the regression uncertainty. The evidence supports a nominal 1 Hz rate, but does not establish measurable clock drift.

[SPECULATION] The 92–106-second timestamp difference could result from several mechanisms:

1. Measurement pipeline delay: the timestamp was generated during phone synchronisation, but the CSV time records a later PC mailbox read.
2. Clock skew: the Android and Windows system clocks differ by approximately 98 seconds.
3. An application-specific offset: the app deliberately encodes Unix time minus a constant.
4. A combination: fixed delay or offset plus variable Bluetooth scheduling, app execution, scanning and connection latency.

The existing R7 dataset cannot distinguish these explanations because it does not provide independently calibrated AUTH-write timestamps.

[EVIDENCE] The R12 value demonstrates the limitation of the fitted origin. At 15:53:20 UTC on November 11, the mailbox contains `0x6AF48B42`, corresponding to 15:35:30 UTC. Its timestamp age is 1,070 seconds, rather than the 972 seconds calculated using T0. The discrepancy is exactly 98 seconds.

### 2.3 Wraparound

[EVIDENCE] Under the full-timestamp interpretation, the 16-bit low word wraps when the high word increments. The November 11 boundary occurred at 05:41:20 UTC. The T0-based model instead predicts a low-word wrap at 05:42:58 UTC.

[SPECULATION] A strict firmware comparison against the full timestamp would reject a correctly advancing T0-based counter because its low word is offset by approximately 98 seconds.

Use 32-bit arithmetic for timestamp construction and age comparisons. For experiments near a low-word wrap, update both low and high words together. The 32-bit Unix timestamp itself will not wrap during these experiments.

### 2.4 Plausible firmware freshness tolerance

No captured trace establishes any acceptance window. The following are experimental hypotheses, not measured tolerances.

| Hypothetical tolerance | Interpretation                                                       |
| ---------------------- | -------------------------------------------------------------------- |
| ±2–5 s                 | Strict current-time validation                                       |
| ±15–30 s               | Moderate timing tolerance                                            |
| ±60–120 s              | Allows substantial clock skew or delayed messages                    |
| ±300 s or more         | Loose replay protection or compatibility allowance                   |
| No time validation     | Timestamp is informational, or another field authenticates the write |

[SPECULATION] A consumer BLE implementation might use 30–120 seconds to accommodate clock differences. A strict few-second window is also technically possible if the app and device clocks are synchronised.

Critical distinction: an error of ±7 seconds in the model is not evidence that the device tolerates ±7 seconds.

Recommended arithmetic test: capture the exact AUTH `WRITE_REQ` time and the Android and Windows UTC clocks, then compare the complete 32-bit value against both clocks. Repeat near a high-word transition. This should precede any firmware freshness-window search.

## 3. Alternative hypotheses, ranked (Q2, Q4)

### 3.1 Critical additional finding: all eight AUTH bytes appear to encode time

[EVIDENCE] Further arithmetic checks reveal that the supposed random and slow-counter fields also have exact timestamp interpretations.

Interpret AUTH as two little-endian unsigned 32-bit integers:

```
unix_seconds = int.from_bytes(auth[0:4], "little")milliseconds_today = int.from_bytes(auth[4:8], "little")
```

For every available complete example, the following relationship holds:

```
milliseconds_today // 1000 == unix_seconds % 86400
```

The second field supplies the time of day to millisecond precision. Its high 16 bits increment approximately every 65.536 seconds. Its low 16 bits look random because they contain the rapidly changing low bits of a millisecond counter.

| Source      | Unix timestamp, decoded | Milliseconds-today, decoded  | Result          |
| ----------- | ----------------------- | ---------------------------- | --------------- |
| R7 cycle 1  | 13:40:23                | `02 ef 15 ce` → 13:40:23.118 | Exact agreement |
| R7 cycle 24 | 14:14:18                | `03 0e 26 3e` → 14:14:18.942 | Exact agreement |
| R10 write 1 | 20:41:18                | `04 70 75 25` → 20:41:18.885 | Exact agreement |
| R10 write 2 | 20:42:54                | `04 71 e9 c7` → 20:42:54.279 | Exact agreement |
| R12 mailbox | 15:35:30                | `03 58 7b 48` → 15:35:30.376 | Exact agreement |

The hexadecimal values in the second column of time fields are shown in decoded integer order; the original AUTH byte sequence is little-endian.

[EVIDENCE] This relationship holds for all 12 R7 auto-harvest samples, both main R10 writes, the R12 sample and the earlier November 10 mailbox example: 16 of 16 complete values.

[EVIDENCE] R10 supplies especially strong independent validation. Its two encoded times differ by 95.394 seconds; their captured ATT writes occur 95.407 seconds apart. The 13 ms difference is consistent with two samples of a running clock.

[EVIDENCE] R7 also contains an arithmetic error: `b5 02` is 693 in little-endian, not 757. The earlier claim that bytes 6–7 decrease from 757 to 751 across sessions is therefore incorrect. The actual change is 693 → 751, consistent with elapsed time.

[SPECULATION — HIGH CONFIDENCE] AUTH is probably a time-synchronisation characteristic or carries a time-setting structure. It may have been misidentified as authentication because it is written before other operations.

This materially changes the interpretation of every previous replay failure. The supplied evidence no longer establishes that an unknown app-layer authentication token exists.

### 3.2 Ranked hypotheses

The rankings concern the cause of the silent hardware probes, not merely whether each mechanism is technically possible.

#### H1. Required initialisation commands or ordering were omitted

Confidence: MEDIUM–HIGH · Rank 1

Hypothesis [SPECULATION]: The firmware requires a state transition involving ACTIVATE `02`, status command `03`, or their effects before accepting `01 05 00`.

Evidence for [EVIDENCE]: R10's successful session includes `AUTH → 02 → 03 → 01 05 00`. R11 and R12 subscribe and write AUTH, then issue `01 05 00` directly. R11 Variant B sends `02` periodically afterwards, which is not equivalent to sending it before the fetch.

Evidence against [EVIDENCE]: The captures demonstrate ordering, not causation. R10's first app session receives live readings after `02` without performing a history download. No controlled probe has shown `03` to be necessary.

Discriminating experiment: With a newly generated, internally consistent time value and known pending history, compare `AUTH → 01 05 00` against `AUTH → 02 → 03 → 01 05 00` on separate fresh connections. Log the `03` response before fetching. DATA only in the second condition supports the prerequisite hypothesis.

#### H2. There is no downloadable history in the tested state

Confidence: MEDIUM · Rank 2

Hypothesis [SPECULATION]: `01 05 00` downloads pending or previously unsynchronised records, rather than all stored records. The device returns silence when nothing is pending.

Evidence for [EVIDENCE]: R12's hardware probe follows a successful app sync. R10 distinguishes a live-only session from a later download session. The November 9 capture contains a large first download followed by a smaller incremental sync.

Evidence against [EVIDENCE]: The November 9 incremental session received 7 notifications after an earlier full download. Thus recent synchronisation does not necessarily eliminate further downloadable data. R11's precise pending-history state was not established.

Discriminating experiment: Collect new sensor measurements without launching the official app. Run the PC fetch using the complete app sequence, then immediately use the app to determine whether it retrieves the accumulated records. If the app retrieves history but the PC remains silent, absence of records is insufficient to explain the result.

#### H3. The device checks the freshness or consistency of its time payload

Confidence: MEDIUM · Rank 3

Hypothesis [SPECULATION]: The device validates the encoded time, possibly comparing the two redundant representations and checking them against an internal clock.

Evidence for [EVIDENCE]: Every successful app session writes a timestamp appropriate to its session. R11 replays a much older value. R12 replays a value whose encoded timestamp is already 1,070 seconds old at the PC read.

Evidence against [EVIDENCE]: No accepted-versus-rejected timestamp comparison exists. The characteristic's persistent readback proves only that the written data is retained. A clock-setting characteristic might accept old values, ignore them, or reset its clock without performing any authentication.

Discriminating experiment: With the full preamble and pending history held constant, compare a current, internally consistent eight-byte timestamp with one deliberately made stale. If only the current value permits DATA, test shorter age differences to establish the actual window.

#### H4. History requires different GATT transport conditions

Confidence: LOW–MEDIUM · Rank 4

Hypothesis [SPECULATION]: The device requires a particular CCCD state, ATT write type, negotiated MTU, or completed indication-confirmation sequence.

Evidence for [EVIDENCE]: R10 negotiates MTU 247, writes DATA CCCD `01 00`, writes COMMAND CCCD `02 00`, and uses ATT Write Requests. R11 reports successful Bleak subscriptions but does not supply equivalent raw ATT evidence in its handoff.

Evidence against [EVIDENCE]: R11 successfully receives 17 live COMMAND indications, confirming at least part of the subscription path. The eight-byte AUTH and three-byte history command fit within the minimum ATT MTU. Successful GATT writes were also reported.

Discriminating experiment: Capture raw nRF52/HCI traffic during the PC probe. Compare CCCD writes, ATT opcodes, MTU exchange, write responses, and indication confirmations against R10. Correct any difference before repeating the history fetch.

#### H5. Another characteristic or connection event establishes session state

Confidence: LOW–MEDIUM · Rank 5

Hypothesis [SPECULATION]: The app obtains or establishes a session identifier, capability, device state, or nonce through another characteristic or through previously established application state.

Evidence for [EVIDENCE]: The November 9 connection includes service discovery and other characteristic reads. The R10 capture begins after its underlying BLE connection was already established. Neither source necessarily captures every earlier app-level operation.

Evidence against [EVIDENCE]: The app never reads AUTH itself. There is no identified nonce-bearing indication, and the eight-byte AUTH payload contains two matching time representations rather than an obvious response to a challenge. BLE pairing is not used by the successful app.

Discriminating experiment: Capture a complete cold-start app connection from advertising through first history DATA, then enumerate every operation missing from the PC implementation. Reproduce any additional state-establishing operation while keeping all other conditions fixed.

#### H6. The `05 <LE-uint32>` indication is required for session readiness

Confidence: LOW · Rank 6

Hypothesis [SPECULATION]: The indication is a status or readiness response that must arrive before history requests are accepted.

Evidence for [EVIDENCE]: R10 shows `03` provoking a `05` indication before the first DATA notification. Subsequent `05` indications occur throughout the download.

Evidence against [EVIDENCE]: The first `05` follows AUTH, so it cannot normally supply the value from which that preceding AUTH write was constructed. The 91 later values are not monotonically decreasing: they fluctuate, mostly between 514 and 717. They are not demonstrated to be record or byte countdowns.

Discriminating experiment: With valid current time and subscriptions, compare fetching immediately after `03` against waiting for its `05` indication and confirming that indication first. Different results implicate status/indication sequencing.

#### H7. Firmware requires a keyed session credential independent of the observed time payload

Confidence: LOW · Rank 7

Hypothesis [SPECULATION]: The app and firmware share a secret, or derive a credential using a device identity, a session nonce, and another unobserved input.

Evidence for [EVIDENCE]: Successful downloads have occurred through the app, but not through the PC. The present captures do not explain every device operation or prove that the protocol is unauthenticated.

Evidence against [EVIDENCE]: All eight AUTH bytes decode as time information. The alleged per-session random value and slow counter are explained without a secret. No challenge-response exchange or separate authentication result has been identified.

Discriminating experiment: First reproduce the full app traffic with a correctly generated time payload. If the PC still fails while the app succeeds under equivalent conditions, capture the full app connection and look for an additional credential-bearing exchange. A discovered, necessary credential would support this hypothesis; the existing AUTH bytes do not.

#### H8. Bytes 4–5 are a nonce or keyed authentication check, and bytes 6–7 enforce a second freshness window

Confidence: VERY LOW · Rank 8

Hypothesis [SPECULATION]: The original four-field interpretation is substantially correct, with bytes 4–5 generated cryptographically and bytes 6–7 acting as a separate time-varying challenge.

Evidence for [EVIDENCE]: These bytes vary across captures and initially appeared random or independently monotonic.

Evidence against [EVIDENCE]: Their complete 32-bit value equals milliseconds since UTC midnight for all 16 available samples. The R7 non-monotonicity argument depends on an arithmetic error.

Discriminating experiment: Collect additional AUTH writes across a UTC midnight boundary and test the complete time relationship. A correct time encoding should reset the second 32-bit field to near zero at midnight while the Unix timestamp continues increasing. This hypothesis is already strongly disfavoured.

### 3.3 Most plausible firmware implementation (Q4)

[SPECULATION] The simplest implementation consistent with the full payload is a time-setting handler followed by a stateful history command processor:

```
// Illustrative model only, NOT reconstructed firmware.

on_time_write(value, length):
    if length != 8:
        return;

    unix_seconds = read_u32_le(value);
    milliseconds_today = read_u32_le(value + 4);

    if (milliseconds_today >= 86400000):
        return;

    if ((milliseconds_today / 1000)
            != (unix_seconds % 86400)):
        return;

    update_clock(unix_seconds, milliseconds_today % 1000);
    time_initialised = true;


on_command_write(value, length):
    if (length == 1 && value[0] == 0x02):
        activate_live_stream();
        return;

    if (length == 1 && value[0] == 0x03):
        send_status_indication();
        return;

    if (length == 3 && matches(value, 0x01, 0x05, 0x00)):
        if (!time_initialised || !history_ready):
            return;

        send_pending_history();
        return;

    // Other command formats are outside this example.
```

[SPECULATION] This model explains why an apparently successful GATT write might produce no history: an ATT Write Response acknowledges transport-level acceptance, while the history application can still refuse, defer, or have nothing to send.

[SPECULATION] A second possible implementation would check timestamp freshness against the device's clock rather than using the write to set that clock. A third would use a separate per-connection authorisation flag. The captures do not distinguish those cases.

[EVIDENCE] The complete R10 `06 XX XX XX XX` writes are associated with pagination, but their parameter origin is not established by the supplied documents. Calling the four bytes device-issued is stronger than the evidence supports. They could be device-derived tokens, app-generated cursor values, checksums, or another stateful parameter. They should not be treated as an authentication challenge without a direct dependency analysis.

## 4. Under-used signals (Q3)

The following observations should be recovered or instrumented before assuming that a hidden authentication algorithm exists.

| Priority | Signal                           | How to observe it                                                                                                           | What it can establish                                                                            |
| -------- | -------------------------------- | --------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| P0       | Exact AUTH write time            | Correlate the complete eight-byte value with the corresponding ATT `WRITE_REQ` timestamp in Android btsnoop                 | Whether AUTH contains the app's current time, rather than an authentication token                |
| P0       | `03` and `05` ordering           | Reconstruct the R10 timeline from CCCD subscription through the first DATA notification, including indication confirmations | Whether the PC omits a mandatory ready/status transition                                         |
| P0       | ATT write outcomes               | Log `WRITE_REQ` (`0x12`), `WRITE_RSP` (`0x13`) and `ERROR_RSP` (`0x01`) for both AUTH and COMMAND                           | Distinguishes transport rejection from application-level silence                                 |
| P0       | Pending-history state            | Compare PC and app downloads after a known period of fresh sensor recording                                                 | Determines whether silence is a valid empty-history response                                     |
| P1       | Android/Windows clock difference | Record Android UTC with `adb shell date` and Windows UTC at the same instant; compare with embedded AUTH time               | Separates cross-clock offset from processing delay                                               |
| P1       | CCCD states                      | Capture writes to DATA CCCD `0x0029` and COMMAND CCCD `0x0026`                                                              | Confirms notify and indicate subscriptions before history starts                                 |
| P1       | Indication confirmation          | Inspect ATT Handle Value Confirmation (`0x1e`) after each COMMAND indication                                                | Detects stalled state machines waiting for confirmation                                          |
| P1       | Write type                       | Verify that Bleak produces ATT Write Requests for AUTH and COMMAND                                                          | Eliminates Write Command versus Write Request differences                                        |
| P1       | MTU negotiation                  | Compare R10's ATT MTU negotiation (247 client / 517 server) with PC negotiation                                             | Determines whether transport configuration affects history delivery                              |
| P1       | AUTH readback behaviour          | Read AUTH repeatedly while the phone is disconnected; compare across new connections and after a known app write            | Establishes whether the server updates the stored value independently                            |
| P2       | Connection parameters            | Record connection interval, latency, supervision timeout and any parameter updates                                          | Tests whether timing or indication acknowledgement behaviour depends on connection configuration |
| P2       | Other characteristic operations  | Inventory all app reads, writes, subscriptions and indications from a complete cold-start session                           | Reveals unreplicated initialisation or a separate credential exchange                            |
| P2       | History pagination dependency    | Correlate each `06` parameter with preceding DATA bytes, status indications, record timestamps and subsequent responses     | Tests whether cursors are generated by the device, app, or deterministic protocol state          |
| P2       | Time-zone dependency             | Compare time payloads with a changed phone time zone while maintaining the same UTC time                                    | Distinguishes UTC milliseconds since midnight from local-time milliseconds since midnight        |

### Additional observations

[EVIDENCE] The earlier interpretation of AUTH as a mailbox is supported: the device returns its last written value and does not continuously update that stored value. This is compatible with a time-setting characteristic. A static readback does not establish that the firmware lacks an independently running clock.

[EVIDENCE] R10 reports negotiated MTU 247 and a history stream containing 240-byte chunks. R11 does not provide an equivalent raw ATT/MTU comparison. Live indications working on the PC establish basic communication but do not prove that larger DATA notifications would be handled correctly.

[EVIDENCE] R9's `01 06 02` indication is an observable response to its bare-`06` experiment, although the R9 handoff notes that an indication counter failed to count it correctly. Its status-byte semantics are unknown. Capture and retain all COMMAND indications, including those that a parser classifies as errors or acknowledgements.

[SPECULATION] A useful debugging technique is to capture and compare the first five seconds of app and PC GATT traffic as ordered ATT event sequences. The first meaningful divergence may reveal the missing prerequisite more quickly than further AUTH-value experiments.

[EVIDENCE] The eight supplied attachments are analysis documents and handoffs, not the original raw HCI or nRF52 capture files. The arithmetic above has been independently recomputed from their recorded bytes, but the raw capture parsing itself has not been independently audited here. In particular, the R10 absolute timestamp mapping and any unreported ATT responses still require direct capture verification.

## 5. Experiment design review (Q5)

### 5.1 Verdict on the proposed decisive experiment

[EVIDENCE] The planned experiment updates bytes 0–1 to a modelled current counter while replaying the remaining six bytes from a previously captured AUTH value.

[SPECULATION — HIGH CONFIDENCE] This is now a poor primary experiment because it constructs an internally inconsistent timestamp.

For example, consider the R12 mailbox:

```
42 8b f4 6a 48 7b 58 03
```

This represents:

```
Unix time:             2026-11-11 15:35:30 UTC
Milliseconds since UTC midnight: 56,130,376
Combined time:         15:35:30.376 UTC
```

Updating only bytes 0–1 to a current time leaves the second timestamp field describing 15:35:30.376. A device checking consistency between the fields could reject the payload even when the first four bytes are otherwise current.

Updating bytes 6–7 separately has the same problem.

Recommendation [SPECULATION]: Preserve the partial-field experiments as negative controls, but generate the primary candidate using both complete time fields from a single clock sample.

### 5.2 Generate a fully consistent eight-byte candidate

The following Python constructs a value following the relationship observed in all 16 samples.

```
import timedef make_time_payload(epoch_ms: int | None = None) -> bytes:    if epoch_ms is None:        epoch_ms = time.time_ns() // 1_000_000    unix_seconds = epoch_ms // 1000    milliseconds_today = epoch_ms % 86_400_000    return (        unix_seconds.to_bytes(4, "little")        + milliseconds_today.to_bytes(4, "little")    )
```

[EVIDENCE] This reproduces the observed internal relationship between all eight bytes.

[SPECULATION] It will reproduce the actual app value only if the app uses the same clock basis and time-zone convention. All supplied captures are from November in the UK, when local time and UTC coincide. Their relationship does not resolve whether the second field is UTC-based or local-time-based.

Before testing against hardware, validate this function against a recent app AUTH write captured with calibrated clocks.

### 5.3 Essential controls

Control A — Complete successful sequence

[SPECULATION] Establish a baseline using:

```
Connect
  → Discover characteristics by UUID
  → Subscribe DATA notify
  → Subscribe COMMAND indicate
  → Write current eight-byte time payload
  → Write 02
  → Write 03
  → Wait for and confirm relevant indication
  → Write 01 05 00
  → Capture all ATT responses, indications and DATA
```

This is based on R10's observed sequence, but the requirement to wait for `05` is itself unproven and should subsequently be tested separately.

Control B — No AUTH write

[SPECULATION] Repeat the full sequence but omit AUTH entirely. A successful history download would strongly disfavor the claim that a per-session AUTH credential is required.

Control C — Omit preamble

[SPECULATION] Use a generated current time payload, but proceed directly to `01 05 00`. Compare against Control A. This isolates the missing initialisation sequence.

Control D — Stale but internally consistent time

[SPECULATION] Generate both timestamp fields from the same deliberately older instant. Compare against Control A to test freshness independently of format consistency.

Because AUTH may set the device clock, test large backwards offsets only when the consequences for stored history timestamps are understood. Restore correct time afterwards.

Control E — Inconsistent timestamp fields

[SPECULATION] Keep Unix seconds current but alter milliseconds-today to describe another second. This tests whether the firmware checks agreement between the two representations.

Control F — Known available history

[SPECULATION] Ensure the sensor has generated new records since the previous official-app download. If the PC receives no history, use the app to check whether those records are in fact available.

### 5.4 Minimal interpretation matrix

| Observation                                     | Interpretation                                                                             |
| ----------------------------------------------- | ------------------------------------------------------------------------------------------ |
| Complete sequence + current time produces DATA  | PC history access achieved; no hidden credential is needed for this sequence               |
| Current time works; omitted AUTH fails          | Time write is required, but whether for authentication or clock setup remains undetermined |
| Current time works; stale consistent time fails | Supports timestamp freshness or a requirement for correct clock state                      |
| Consistent time works; inconsistent fields fail | Supports checking both time representations                                                |
| Full preamble works; direct fetch fails         | Supports a required command/state transition                                               |
| AUTH omitted and history still flows            | AUTH is not a prerequisite for history in this state                                       |
| PC silent, app retrieves newly recorded history | Empty history cannot explain the PC failure                                                |
| Both PC and app retrieve no history             | Inconclusive; investigate record availability                                              |
| Every PC variant is silent despite app success  | Investigate transport/state differences before introducing cryptographic explanations      |

[SPECULATION] Order matters because a successful download might consume pending data or advance a stored cursor. Do not assume two sequential tests operate against identical history state. Replenish history or validate persistence between comparisons.

### 5.5 Criteria for calling the experiment decisive

A positive result is straightforward: the PC receives DATA notifications following its fetch command and can decode new records.

A negative result becomes informative only if the following have been established:

- [EVIDENCE] The probe used an app-matching command sequence and the correct ATT write types.
- [EVIDENCE] The time payload was internally consistent and matched the intended clock.
- [EVIDENCE] Subscriptions and indication confirmations completed.
- [EVIDENCE] The device had history available, demonstrated by an app positive control.
- [EVIDENCE] The PC received the expected ATT responses and relevant status indications, or their absence was recorded.

These are proposed acceptance criteria for the next probe, not claims that existing R11/R12 experiments satisfy them.

## 6. Prioritized experiment list

The following list is cheapest-first, with offline analysis preceding hardware changes. Each experiment should record full timestamps, raw command bytes, ATT outcomes, characteristic UUIDs, and observed notifications. Treat an inconclusive result as such.

1. Re-derive the eight-byte time structure from every available capture.

   Offline · Highest priority

   Procedure: Parse all complete AUTH writes as `uint32 LE Unix seconds` and `uint32 LE milliseconds since midnight`. Assert `ms_today // 1000 == unix_seconds % 86400`. Correct R7's `b5 02` conversion and remove the unsupported nonce/day-key conclusions.

   Expected: All 16 documented samples pass; additional raw-capture samples should also pass. Any mismatch requires checking parser offsets, endianness, sample timing and whether multiple payload formats exist.
2. Reconstruct R10's successful connection setup precisely.

   Offline

   Procedure: Produce an ATT-level timeline from first visible CCCD write to first DATA notification, including `02`, `03`, `05`, AUTH, MTU negotiation, Write Responses and indication confirmations.

   Expected: Confirms whether the current `AUTH → 02 → 03 → 01 05 00` description omits any required operation. A revised sequence becomes the reference for subsequent probes.
3. Determine the source and timing of the app's time payload.

   Phone capture

   Procedure: Capture a fresh app AUTH write while recording Android UTC, PC UTC and HCI timestamps. Compare all eight bytes to the clocks at write time.

   Expected: A millisecond-accurate match strongly supports direct clock encoding. A persistent offset supports clock skew or application adjustment. A variable lag suggests that the value was constructed earlier than the ATT write.
4. Validate whether new history is available.

   Hardware · No protocol mutation

   Procedure: Allow the device to record activity with the app disconnected. Attempt PC retrieval, then check the app's ability to retrieve the newly accumulated records.

   Expected: App DATA after PC silence eliminates empty history as the sole explanation. No DATA from either is inconclusive until record generation is independently established.
5. Test complete time generation with the full app preamble.

   Primary hardware test

   Procedure: Generate both 32-bit time fields from one instant, connect, subscribe, write AUTH using ATT Write Request, send `02`, send `03`, handle the indication, and send `01 05 00`.

   Expected: DATA establishes a working candidate protocol. A `05` indication without DATA demonstrates at least some successful status processing. Complete silence requires transport/state investigation and does not prove a secret is missing.
6. Remove the AUTH write while retaining the full preamble.

   Hardware

   Procedure: Repeat experiment 5 with the AUTH write omitted on a fresh connection and with history available.

   Expected: DATA means AUTH is unnecessary for that history transaction. No DATA, when experiment 5 succeeds, establishes a prerequisite involving AUTH, though not necessarily authentication.
7. Ablate the `02` and `03` preamble.

   Hardware

   Procedure: With freshly generated time and available history, compare full preamble, `02` only, `03` only and neither. Send all initialisation commands before `01 05 00`.

   Expected: Only the full sequence succeeding indicates both commands or their ordering may matter. Success with `03` only implicates status initialisation; success with `02` only implicates activation. Identical positive results rule out those steps as requirements under the tested conditions.
8. Test timestamp consistency and limited freshness offsets.

   Hardware · After positive control

   Procedure: With experiment 5 working, first alter only the millisecond field to create an inconsistent pair. Then compare consistent current time against modest consistent offsets, such as 2, 5, 15, 30 and 60 seconds. Restore correct device time after tests.

   Expected: Consistency-dependent results identify validation of the two time fields. An age-dependent cutoff supports freshness enforcement. No difference suggests these checks are absent, loose, or unrelated to history access.
9. Test whether waiting for the `05` indication is required.

   Hardware

   Procedure: Compare `03 → wait for 05 → 01 05 00` against `03 → 01 05 00`, holding the rest of a working sequence constant. Maintain required ATT indication confirmations.

   Expected: DATA only after waiting supports a readiness dependency. DATA in both conditions indicates no such timing requirement in the tested state. An ATT-level stall after missing confirmation would indicate a transport sequencing problem.
10. Match PC transport behaviour against the app.

    Hardware

    Procedure: Compare MTU, CCCDs, ATT Write Requests, write-response ordering, indication confirmation and relevant connection parameters. Re-run the working candidate after correcting differences.

    Expected: A transport change that restores DATA isolates a transport-dependent cause. Matching traffic with continued silence shifts attention towards application state, history availability or missing protocol operations.
11. Investigate hidden session state only if the preceding experiments fail.

    Capture-intensive

    Procedure: Capture the official app from advertising through a successful history download, including every characteristic operation. Diff against the PC sequence and identify any additional state-establishing exchange.

    Expected: An unreplicated read/write/indication creates a new testable hypothesis. No meaningful difference suggests that environmental state or device-side history state needs further investigation; it does not independently establish cryptography.
12. Resolve pagination and terminal conditions after initial history succeeds.

    Protocol completion

    Procedure: Correlate all complete `06 XX XX XX XX` writes with preceding DATA and COMMAND indications. Test whether app-equivalent paging is required and whether repeating `01 05 00` re-requests, duplicates or advances records.

    Expected: A reproducible dependency on preceding traffic identifies a cursor-generation mechanism. A terminal indication or repeatable empty response can replace speculative silence-based completion. Do not issue destructive commands or assume unknown tokens can be synthesised.

Final assessment [SPECULATION, strongly supported by the decoded bytes]: The most important result of this review is that the apparent eight-byte authentication token is explainable entirely as time data. The project's immediate working hypothesis should therefore change from recover an unknown per-session secret to replicate time synchronisation, initialisation and history-fetch state accurately. Further cryptographic investigation should depend on evidence of an actual credential check, rather than on silent responses to incomplete replay sequences.