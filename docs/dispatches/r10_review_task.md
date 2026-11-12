You are acting as the PM (read .clinerules/ first). One task at a time; reviewer
sign-off before done; no MACs or secrets in committed files; Windows PowerShell only.

STAGE 1 - Independent Reviewer pass on R10 (self-reviewed only so far; read
.clinerules/30-reviewer.md). Re-derive the key claims from the extracted btsnoop
files in research/captures/ (gitignored, on disk): 6130+905 records parse to EOF;
AUTH writes 8 bytes complete; 275 COMMAND writes complete; 265 DATA NTFs /
43,912 bytes; 01 05 00 initiates DATA; 5-byte 06 paginates. Write numbered
findings into docs/handoffs/R10.md under Review, then mark R10 done in
docs/TASKS.md.

STAGE 2 - Two analyses R10 left open (they feed C6), from the same capture:
a. Dump all 91 five-byte 06 write values in order. Determine the 4-byte parameter
   pattern: monotonic? fixed deltas? correlated with DATA byte offsets,
   notification counts, timestamps, or the 05-countdown values? This decides
   whether the PC can generate pagination cursors or must reuse 01 05 00.
b. Correlate the 05 <LE-uint32> countdown indications (717 down to 13) against
   bytes/records delivered to determine semantics (records remaining? bytes
   remaining?). This gives the download state machine a deterministic end signal.
Record both in docs/research/command-write-inventory.md section 9.

STAGE 3 - R11 (Researcher, HARDWARE, decisive experiment): fresh mailbox replay +
01 05 00 has NEVER been tested (all prior replays used bare 06; all prior 01 05 00
used static AUTH_KEY or no auth). Write research/r11_mailbox_0105_probe.py:
connect -> subscribe DATA+COMMAND -> read AUTH mailbox -> write the exact 8-byte
value back -> write 01 05 00 to COMMAND -> capture 90 s, logging every notification
hex. Then a variant B: same but also ACTIVATE 02 every 5 s. Phone BT is OFF
(James confirmed). Save logs to research/captures/ (gitignored). If DATA
notifications arrive, save a fixture (no MAC) - this would unblock everything.
Report the result explicitly either way.

STAGE 4 - C6 (Coder, after R11): update constants.py (CMD_FETCH_HISTORY = 01 05 00;
add pagination/status command constants per Stage 2 findings), update
client.fetch_history to use the real command grammar and the countdown end signal,
extract a history fixture from the R10 capture for tests, update tests. Then, if
R11 showed history flows, run the hardware confirmation probe. ruff + mypy clean,
reviewer sign-off, commit.

Chain stages with review + commit between each. Return to James only for hardware
failures or human decisions.
