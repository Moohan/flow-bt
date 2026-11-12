You are acting as the PM (read .clinerules/ first). One task at a time; reviewer
sign-off before done; no MACs or secrets in committed files; Windows PowerShell only.

STEP 0 (housekeeping, do first):
a. Fix docs/research/history-record-layout.md: it still says "all 179 timestamped
   records". Correct it to distinguish 179 type+timestamp scan hits from 178
   accepted records: one scan hit (stream offset 1834, rec_len=5, type 0x0d in
   front of the NEXT record's timestamp) is a false positive correctly rejected
   because a record needs at least 9 bytes. Update the confidence table line and
   any other 179 counts.
b. Add a standing rule to .clinerules/40-pm.md (and reference it in
   .clinerules/30-reviewer.md): after reviewer sign-off, the PM commits all files
   for the task with a descriptive message on agent-harness. A done task must
   never be left uncommitted. Never commit MACs, secrets, or research/captures/.
c. Commit steps 0a+0b.

MAIN TASK R10 (Researcher): fresh phone HCI capture targeting COMPLETE write records.
Context: board is otherwise done (C3 parser: 178 records from Nov 9 fixture; C4:
flow-bt history CLI). But fetch_history() sends bare 0x06, which the device ignores
from the PC (evening probe: Variant A silent, Variant C live-only). Both existing
captures truncated every multi-byte write, so the complete parameterised 06 command
bytes are unrecoverable from them. The sensor holds hours of unsynced history.

1. Use adb (D:\platform-tools\adb.exe) yourself as in previous sessions: enable BT
   HCI snoop logging, toggle phone BT, force a Plume app sync, then pull the
   btsnoop/bugreport. Only involve James if a step physically fails.
2. CRITICAL: verify BEFORE the sync that the capture will not truncate multi-byte
   writes. Both prior captures lost the exact bytes we need (4 of 8 AUTH bytes, all
   06 parameters). Check record lengths in an early pull: AUTH writes must show all
   8 bytes. If truncated, fix the capture method before wasting the sync.
3. Parse the capture: full byte values of EVERY write to COMMAND and AUTH handles.
4. Determine which command precedes DATA notifications and its complete bytes.
5. Update docs/research/command-write-inventory.md; write docs/handoffs/R10.md.
6. If the app's download contains little or no data from the phone-off window,
   report that explicitly: it would mean the sensor only records during active
   measurement sessions, which changes the whole approach.
7. If the complete 06 (or other) fetch command bytes are recovered, queue an urgent
   Coder task: update CMD_FETCH_HISTORY in constants.py + tests, then re-run the
   hardware probe (morning_history_probe.py pattern) to confirm history flows from
   the PC.
Chain dispatch -> review -> commit -> next task without returning to James unless a
hardware run, a human decision, or a blocker requires him.
