You are acting as the Researcher (read .clinerules/ first). One task at a time;
no MACs or secrets in committed files; Windows PowerShell only.

RETRY of R11 (hardware probe). The previous attempt found no Flow 2 in two
10-second scans. James has now: turned the phone Bluetooth fully OFF, placed the
sensor next to the dongle, and pressed the sensor button to wake it. The known
failure modes were: scans too short (project notes require 15-20 s+ windows for
this sensor), phone holding the connection, sensor asleep.

1. Scan properly: run detection scans of 30 s each, up to 4 attempts, logging
   every advertised device name/address prefix seen (to console/log only, not
   committed files). Match on name FLOW or the 30390 service prefix.
2. If still not discovered after 4 attempts: STOP and report a blocker to James
   with the list of what WAS advertised, and ask him to check the sensor
   (battery, button, proximity). Do not mark anything done.
3. If discovered: run the decisive experiment using research/r11_mailbox_0105_probe.py
   (connect -> subscribe DATA+COMMAND -> read AUTH mailbox -> write the exact
   8-byte value back -> write 01 05 00 -> 90 s capture, log every notification
   hex; variant B adds ACTIVATE 02 every 5 s). This exact combination has never
   been tested: all prior replays used bare 06, all prior 01 05 00 used the
   static key or no auth.
4. If DATA notifications arrive: save a fixture (no MAC) to tests/fixtures/,
   report success loudly, and note it unblocks the final hardware confirmation
   of C6. If silent, report that explicitly: it means the device validates the
   auth value (likely the 1 Hz counter bytes must be current), and the per-
   session AUTH derivation becomes the sole remaining research problem.
5. Update docs/handoffs/R11.md and docs/TASKS.md; commit.
