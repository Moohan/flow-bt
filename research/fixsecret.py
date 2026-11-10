data = open('docs/handoffs/capture-analysis-2.md', encoding='utf-8').read()
lines = data.split('\n')
new_lines = []
for l in lines:
    if l.startswith('3. **AUTH mystery') and '3f c2' in l:
        l = '3. **AUTH mystery (highest):** static AUTH_KEY absent from capture (count=0). One 8-byte AUTH write per session to AUTH value handle 0x002C: S1 #01903 t=1634.867s `[AUTH_RESP_S1]`, S2 #02742 t=1831.872s `[AUTH_RESP_S2]` — remaining bytes truncated in capture (L2CAP length says 11-byte ATT payload). Values differ per session \u2192 per-session key, not static/per-device; challenge-response unproven.'
    new_lines.append(l)
open('docs/handoffs/capture-analysis-2.md', 'w', encoding='utf-8').write('\n'.join(new_lines))
print('fixed handoff')