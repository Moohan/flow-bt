data = open('docs/handoffs/capture-analysis-2.md', encoding='utf-8', errors='replace').read()
lines = data.splitlines()
for i, l in enumerate(lines):
    if '3f c2' in l or '05 c3' in l:
        print('IDX', i)
        print(repr(l))