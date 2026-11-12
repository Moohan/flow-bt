You are acting as the PM (read .clinerules/ first). One task at a time; reviewer
sign-off before done; no MACs or secrets in committed files; Windows PowerShell only.

CONTINUATION of task R10. A previous run was aborted mid-task. State so far:
housekeeping committed as 0f66744 (doc fix + commit rule; do not redo).
UPDATE: the bugreport zip EXISTS (about 30 MB) at
research/captures/r10_bugreport_20261110_2044Z.zip, taken 2026-11-10 ~20:44 while
the Plume app was open and BLE scan traffic was visible in logcat. The phone is
NOW USB-connected to this PC and is near the sensor.

1. Open the zip and extract the btsnoop log (look under FS/data/misc/bluedroid/
   or similar). Copy it to research/captures/ (gitignored).
2. TRUNCATION CHECK (the whole point of R10): parse the btsnoop and verify that
   AUTH writes carry all 8 bytes and multi-byte COMMAND writes are complete.
   Also determine whether the capture window contains an actual GATT connection
   to the Flow sensor with a history download, or only scanning.
3. If the capture is complete AND contains a sync: extract full byte values of
   EVERY write to COMMAND and AUTH handles; determine which command precedes
   DATA notifications and its complete bytes. Skip to step 5.
4. If the capture is truncated OR contains no sync: perform a FRESH capture
   end-to-end yourself via adb: enable bluetooth_hci_snoop_log_enabled=1, cycle
   BT off/on, launch com.plumelabs.flow/.activity.SplashActivity, wait 2-3 min
   for the sync (poll with sleeps under 25 s per shell call), then take a new
   bugreport via Start-Process and poll for the zip. Verify the new capture the
   same way. Involve James only if a physical step fails.
5. Update docs/research/command-write-inventory.md; write docs/handoffs/R10.md.
   If the app downloaded little or no data from the phone-off window, report
   that explicitly: it would mean the sensor only records during active
   measurement sessions.
6. If the complete 06 (or other) fetch command bytes are recovered, queue an
   urgent Coder task: update CMD_FETCH_HISTORY in constants.py + tests, then
   re-run the hardware probe (morning_history_probe.py pattern) to confirm
   history flows from the PC.
Chain dispatch -> review -> commit -> next task without returning to James unless
a hardware run, a human decision, or a blocker requires him.
