You are acting as the PM (read .clinerules/ first). One task at a time; reviewer
sign-off before done; no MACs or secrets in committed files; Windows PowerShell only.

STAGE 1 - Reviewer pass on R11 (in-review, self-checked only). Verify the R11
handoff claims against the gitignored run logs in research/captures/ (scan
discovery, variant A 0/0, variant B 0 DATA + 17 live CMD indications, probe
script robustness fixes). Write findings into docs/handoffs/R11.md, mark R11
done in docs/TASKS.md if no Critical.

STAGE 2 - R12 analysis (no hardware): consolidate every AUTH value + timestamp
across all sources on disk: R7 auto-harvest CSV, R10 btsnoop (3 values), R11
probe logs (mailbox reads), Nov 9 capture writes. Tasks:
a. Verify the hypothesis bytes 0-1 = (unix_seconds - 1794310242) mod 65536
   (slope ~1.0008). Report T0 stability and residuals.
b. CRITICAL: from the R11 probe logs, determine whether the mailbox value read
   on Nov 11 still held the last app-written value (bytes 0-1 ~ 0x81ce/0x821c,
   i.e. static mailbox) or a ticked/current value (~0x81a2 region, i.e. the
   device maintains the counter itself). This distinction decides everything.
c. Determine Nov 11 bytes 2-3 from any Nov 11 source; test day-constant
   hypotheses against Nov 9 (f1 6a) and Nov 10 (f3 6a).
d. Re-examine bytes 6-7 rate across days.
Record in docs/research/auth-value-structure.md (new section) + handoff.

STAGE 3 - R12 hardware (the untested combination). Phone is USB-connected; use
adb (D:\platform-tools\adb.exe) to drive it yourself:
1. Enable HCI snoop capture (as R10) so the sync is also recorded.
2. Phone BT on -> force Plume app sync (launch com.plumelabs.flow/
   .activity.SplashActivity) -> wait for sync completion (poll logcat/btsnoop
   for the download ending, up to 5 min).
3. IMMEDIATELY: phone BT off via adb (svc bluetooth disable), then PC connects:
   subscribe -> read AUTH mailbox -> write exact value back -> write 01 05 00
   -> 90 s capture (variant B: + ACTIVATE every 5 s). Log everything.
4. If DATA flows: save fixture (no MAC), declare auth solved (freshness window),
   and immediately run the full C6 hardware confirmation (fetch -> parse -> CSV).
5. If silent even with a fresh same-day value: the device validates something
   unforgeable. Report that explicitly.
STAGE 4 - If Stage 3 is silent: pull the Plume APK for static analysis:
adb shell pm path com.plumelabs.flow -> adb pull to research/captures/
(gitignored). Unzip; inventory classes.dex; search for the AUTH characteristic
UUID, crypto constants (AES/HMAC), and time/counter usage. Pure-Python dex
string extraction is fine; report what the auth derivation looks like. Do NOT
commit the APK or any extracted secret; document findings in
docs/research/auth_derivation_apk_analysis.md.

Chain stages with review + commit between each. Return to James only for
hardware failures or human decisions.
