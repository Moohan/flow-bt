---
name: flow-hardware-probe
description: Plan or perform a bounded, explicitly authorised Flow 2 BLE hardware probe using the maintained research.probe tool on the Windows workstation. Use for Q5, GATT/mailbox inspection, current live or history positive controls.
---

# Controlled hardware observation

**This skill never grants permission.** Only the assigned researcher may
execute the mode explicitly authorised in the dispatch. Default is none.
Read the role brief, protocol.md, dead-ends.md and research/README.md.

- For none: plan or analyse existing evidence offline. Do not discover,
  connect, use ADB, or modify device or phone settings.
- For read-only: use only the documented discovery/GATT/mailbox operations.
  For known-sequence: additionally permit one documented live or history
  positive-control attempt. Do not pair, reset, clear history, replay stale
  values, transmit guessed cursors, or run ablations. Escalate new device
  writes to the user.
- Before a permitted attempt, confirm the adapter and sensor are available,
  the app has released the sensor and no prior probe is still running.
  If not, report the blocker. Do not manipulate the phone to remove it.
- Inspect `python -m research.probe --help` and select the documented
  mode. Device address is a local runtime argument; never add it to
  tracked files, structured agent results, or shared logs. Do not repeat
  a hardware attempt just because a model call failed.
- Run one supervised local process. If a long shell operation must be
  delegated to Start-Process, retain the exact process handle, wait for
  its exit and verify that capture completion/error events exist before
  continuing. Never leave a detached probe running after the stage ends.
- Record the selected mode, relative timing, characteristic and command
  counts, byte lengths, actual termination/error and sanitised evidence
  references. Keep raw captures in research/captures/. Do not send raw
  captures to LiteLLM or external services. A write acknowledgement,
  timeout or silence alone does not establish successful history recovery.

If there is an abnormal termination, leave partial evidence intact,
report the uncertainty, and do not retry until the device/process state
is verified. No new experimental scripts unless justified and reviewed.
