import os
pats=[b'E4:3D',b'B4:C2',b'3f c2 f1',b'05 c3 f1',b'a5 97']
for f in ['docs/research/capture-analysis-2.md','docs/handoffs/capture-analysis-2.md']:
    d=open(f,'rb').read()
    hits=[p for p in pats if p in d]
    print(f, 'CLEAN' if not hits else ('HITS: '+str(hits)))
for f in ['docs/research/capture-analysis-2.md','docs/handoffs/capture-analysis-2.md','docs/research/protocol-hypotheses.md','docs/TASKS.md']:
    print(f, 'EXISTS' if os.path.exists(f) else 'MISSING')