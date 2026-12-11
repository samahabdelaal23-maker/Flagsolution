"""Turn the Odoo 18 user documentation (RST) into compact text chunks."""
import gzip, json, os, re, sys

SRC, OUT = sys.argv[1], sys.argv[2]
HEAD_CHARS = set('=-~^"*+#`:.\'_')
DROP_BLOCKS = ('image', 'figure', 'toctree', 'raw', 'only', 'cards', 'card', 'youtube',
               'video', 'include', 'list-table', 'csv-table', 'tabularcolumns', 'rst-class',
               'spoiler', 'example', 'admonition', 'tabs', 'tab', 'group-tab', 'code-block',
               'container', 'meta', 'nodisplay')
KEEP_LABEL = {'note': 'Note', 'tip': 'Tip', 'important': 'Important', 'warning': 'Warning',
              'seealso': 'See also', 'danger': 'Warning', 'caution': 'Warning', 'example': 'Example'}

def inline(t):
    t = re.sub(r':(?:menuselection|guilabel):`([^`]*)`', lambda m: m.group(1).replace('-->', '→'), t)
    t = re.sub(r':(?:ref|doc):`([^`<]*?)\s*<[^>]*>`', r'\1', t)
    t = re.sub(r':doc:`([^`]*)`', lambda m: m.group(1).rstrip('/').split('/')[-1].replace('_', ' '), t)
    t = re.sub(r':ref:`([^`]*)`', lambda m: m.group(1).split('/')[-1].replace('_', ' ').replace('-', ' '), t)
    t = re.sub(r':abbr:`([^`(]*)(?:\([^)]*\))?`', r'\1', t)
    t = re.sub(r':[a-z\-]+:`([^`]*)`', r'\1', t)
    t = re.sub(r'`([^`<]+?)\s*<[^>]+>`__?', r'\1', t)
    t = re.sub(r'``([^`]*)``', r'\1', t)
    t = re.sub(r'\|([A-Za-z0-9_\- ]+)\|', r'\1', t)
    t = t.replace('-->', '→')
    t = re.sub(r':(?:menuselection|guilabel|ref|doc|abbr):`([^`]*)`', lambda m: ' '.join(m.group(1).split()), t)
    t = re.sub(r'\b[Oo]doo\b', 'the system', t)
    t = re.sub(r'(^|[.!?:]\s+|\n\s*)the system', lambda m: m.group(1) + 'The system', t)
    return t

def parse(path):
    lines = open(path, encoding='utf-8').read().split('\n')
    out, i, skip_indent = [], 0, None
    while i < len(lines):
        ln = lines[i]
        if skip_indent is not None:
            if ln.strip() == '' or (len(ln) - len(ln.lstrip())) > skip_indent:
                i += 1; continue
            skip_indent = None
        m = re.match(r'^(\s*)\.\. ([a-zA-Z\-]+)::\s*(.*)$', ln)
        if m:
            ind, name, arg = len(m.group(1)), m.group(2).lower(), m.group(3)
            if name in KEEP_LABEL:
                out.append(('T', KEEP_LABEL[name] + ': ' + inline(arg)))
                # skip option lines like :title:
                i += 1
                while i < len(lines) and re.match(r'^\s+:[a-z\-]+:', lines[i]):
                    i += 1
                continue
            skip_indent = ind; i += 1; continue
        if re.match(r'^\s*\.\. ', ln):          # labels, substitutions, comments
            skip_indent = len(ln) - len(ln.lstrip()); i += 1; continue
        s = ln.strip()
        # heading with overline
        if s and len(set(s)) == 1 and s[0] in HEAD_CHARS and len(s) >= 3 and i + 2 < len(lines) \
                and lines[i + 2].strip() == s and lines[i + 1].strip():
            out.append(('H', inline(lines[i + 1].strip()))); i += 3; continue
        if s and i + 1 < len(lines):
            u = lines[i + 1].strip()
            if u and len(set(u)) == 1 and u[0] in HEAD_CHARS and len(u) >= max(3, len(s) - 2) \
                    and not (len(set(s)) == 1):
                out.append(('H', inline(s))); i += 2; continue
        out.append(('T', ln.rstrip()))
        i += 1
    return out

def tidy(txt):
    txt = re.sub(r'[ \t]+\n', '\n', txt)
    txt = re.sub(r'\n{3,}', '\n\n', txt)
    return txt.strip()

chunks = []
for root, _, files in os.walk(SRC):
    for f in sorted(files):
        if not f.endswith('.rst'):
            continue
        p = os.path.join(root, f)
        rel = os.path.relpath(p, SRC)[:-4]
        items = parse(p)
        page, sec, buf = None, None, []
        def flush():
            body = tidy(inline('\n'.join(buf)))
            if len(body) < 60:
                return
            title = page if not sec or sec == page else f'{page} > {sec}'
            while body:
                part, body = body[:2400], body[2400:]
                if body:   # cut on paragraph boundary
                    k = part.rfind('\n\n')
                    if k > 800:
                        body = part[k:] + body; part = part[:k]
                chunks.append([title or rel, rel.split('/')[0], tidy(part)])
        for kind, txt in items:
            if kind == 'H':
                flush(); buf = []
                if page is None: page = txt
                sec = txt
            else:
                buf.append(txt)
        flush()

json.dump(chunks, gzip.open(OUT, 'wt', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
print(len(chunks), 'chunks', os.path.getsize(OUT), 'bytes gz')
