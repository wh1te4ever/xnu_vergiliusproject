#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Download the list of files in Apple's public xnu repository for every xnu tag
used by the extracted kernels (data/xnu-trees/<tag>.txt).

build_site.py uses these lists to only emit "view source" links that exist.
Without them it still works, but links fewer headers.

  python3 tools/fetch_xnu_tree.py            # tags found in data/**.json.gz
  python3 tools/fetch_xnu_tree.py xnu-8019.41.5
"""
from __future__ import print_function

import gzip
import json
import os
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = 'https://api.github.com/repos/apple-oss-distributions/xnu/git/trees/%s?recursive=1'


def tags_from_data(data_dir):
    tags = set()
    for d, _dirs, files in os.walk(data_dir):
        for fn in files:
            if fn.endswith('.json.gz'):
                with gzip.open(os.path.join(d, fn), 'rb') as f:
                    # the kernel block is at the start of the document
                    head = f.read(4096).decode('utf-8', 'replace')
                i = head.find('"xnu":"')
                if i >= 0:
                    tags.add(head[i + 7:head.index('"', i + 7)])
    return sorted(tags)


def fetch(tag, out_dir):
    out = os.path.join(out_dir, tag + '.txt')
    if os.path.exists(out):
        print('exists: %s' % os.path.relpath(out, ROOT))
        return
    req = urllib.request.Request(API % tag, headers={'Accept': 'application/vnd.github+json',
                                                     'User-Agent': 'xnu-vergilius-site-builder'})
    tok = os.environ.get('GITHUB_TOKEN')
    if tok:
        req.add_header('Authorization', 'Bearer ' + tok)
    with urllib.request.urlopen(req, timeout=60) as r:
        doc = json.loads(r.read().decode('utf-8'))
    if doc.get('truncated'):
        print('warning: tree for %s is truncated' % tag)
    paths = sorted(e['path'] for e in doc.get('tree', []) if e.get('type') == 'blob')
    if not os.path.isdir(out_dir):
        os.makedirs(out_dir)
    with open(out, 'w') as f:
        f.write('\n'.join(paths) + '\n')
    print('%s: %d files -> %s' % (tag, len(paths), os.path.relpath(out, ROOT)))


def main():
    data_dir = os.path.join(ROOT, 'data')
    tags = sys.argv[1:] or tags_from_data(data_dir)
    if not tags:
        raise SystemExit('no xnu tags found; run tools/extract.py first or pass a tag')
    for t in tags:
        fetch(t, os.path.join(data_dir, 'xnu-trees'))


if __name__ == '__main__':
    main()
