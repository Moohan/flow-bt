data = open('docs/handoffs/capture-analysis-2.md', encoding='utf-8', errors='replace').read()
for line in data.splitlines():
    if '3f c2' in line or '05 c3' in line:
        print('LINE:', line[:200])