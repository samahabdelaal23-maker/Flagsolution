"""Small in-memory search over the user documentation (BM25)."""
import gzip
import json
import math
import os
import re
import threading
from collections import Counter, defaultdict

KB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'data', 'kb.json.gz')
STOP = set("""a an and are as at be by can for from has have how i if in into is it its of on or
that the their then there these this to was what when where which who will with you your
do does doing my me we our should would could not no yes so than too very just also may
using use used""".split())
TOKEN = re.compile(r'[a-z0-9]+')

_lock = threading.Lock()
_index = None


def _stem(w):
    for suf in ('ies', 'es', 's'):
        if len(w) > 4 and w.endswith(suf):
            return w[:-len(suf)] + ('y' if suf == 'ies' else '')
    return w


def tokens(text):
    return [_stem(t) for t in TOKEN.findall(text.lower()) if t not in STOP and len(t) > 1]


def _build():
    with gzip.open(KB_PATH, 'rt', encoding='utf-8') as f:
        chunks = json.load(f)
    postings = defaultdict(list)
    lengths = []
    for i, (title, _area, text) in enumerate(chunks):
        tf = Counter(tokens(text))
        for t in tokens(title):
            tf[t] += 3          # titles count more
        lengths.append(sum(tf.values()) or 1)
        for t, n in tf.items():
            postings[t].append((i, n))
    avg = sum(lengths) / len(lengths)
    return {'chunks': chunks, 'postings': postings, 'lengths': lengths, 'avg': avg}


def get_index():
    global _index
    if _index is None:
        with _lock:
            if _index is None:
                _index = _build()
    return _index


def search(query, limit=5):
    idx = get_index()
    n = len(idx['chunks'])
    scores = defaultdict(float)
    k1, b = 1.4, 0.75
    for t in set(tokens(query)):
        plist = idx['postings'].get(t)
        if not plist:
            continue
        idf = math.log(1 + (n - len(plist) + 0.5) / (len(plist) + 0.5))
        for i, tf in plist:
            dl = idx['lengths'][i]
            scores[i] += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * dl / idx['avg']))
    best = sorted(scores, key=scores.get, reverse=True)[:limit]
    return [{'title': idx['chunks'][i][0], 'text': idx['chunks'][i][2][:1800]} for i in best]
