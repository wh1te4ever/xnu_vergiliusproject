#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Build the static web site (docs/) from the JSON files written by extract.py.

The output is deliberately old-fashioned: HTML 4.01 Transitional, no CSS, no
JavaScript, no images, ASCII only, relative links that always name an
index.html file.  It renders in Mosaic-era browsers, text browsers such as
Lynx, and works from a plain file:// checkout as well as on GitHub Pages.

  python3 tools/build_site.py            # data/**.json.gz -> docs/
"""
from __future__ import print_function

import argparse
import collections
import gzip
import hashlib
import json
import os
import re
import shutil
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

KIND_DIR = {'struct': 'struct', 'class': 'class', 'union': 'union',
            'enum': 'enum', 'typedef': 'typedef'}
KIND_INDEX = {'struct': 'structs.html', 'class': 'classes.html', 'union': 'unions.html',
              'enum': 'enums.html', 'typedef': 'typedefs.html'}
KIND_TITLE = {'struct': 'Structures', 'class': 'C++ classes', 'union': 'Unions',
              'enum': 'Enumerations', 'typedef': 'Typedefs'}
KIND_ORDER = ('struct', 'class', 'union', 'enum', 'typedef')
REFKIND = {'struct': 'struct', 'class': 'struct', 'union': 'union', 'enum': 'enum',
           'typedef': 'typedef'}
PTRAUTH_KEYS = {0: 'IA', 1: 'IB', 2: 'DA', 3: 'DB'}
QUALS = ('c', 'vo', 're', 'at', 'pa')
QUAL_WORD = {'c': 'const', 'vo': 'volatile', 're': 'restrict', 'at': '_Atomic'}
PTRSYM = {'p': '*', 'r': '&amp;', 'rr': '&amp;&amp;'}
POINTER_SIZE = 8

DOCTYPE = ('<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01 Transitional//EN" '
           '"http://www.w3.org/TR/html4/loose.dtd">')

_WIN_RESERVED = set(['con', 'prn', 'aux', 'nul'] + ['com%d' % i for i in range(1, 10)]
                    + ['lpt%d' % i for i in range(1, 10)])
_SAFE = set('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_')
_TAG_RE = re.compile(r'<[^>]*>')
_ENT_RE = re.compile(r'&[#A-Za-z0-9]+;')


# --------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------
def esc(s):
    if s is None:
        return ''
    s = str(s)
    s = s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')
    try:
        s.encode('ascii')
    except UnicodeEncodeError:
        s = s.encode('ascii', 'xmlcharrefreplace').decode('ascii')
    return s


def vlen(html):
    """Visible length of an HTML fragment inside <pre>."""
    return len(_ENT_RE.sub('x', _TAG_RE.sub('', html)))


def hx(n):
    return '0x%x' % n


def sha6(s):
    return hashlib.sha1(s.encode('utf-8')).hexdigest()[:6]


def slug_base(name):
    s = name.replace('::', '.')
    out = []
    for ch in s:
        if ch in _SAFE or ch == '.':
            out.append(ch)
        else:
            out.append('-%02x' % (ord(ch) & 0xff))
    s = ''.join(out)
    if len(s) > 120:
        s = s[:100] + '-' + hashlib.sha1(name.encode('utf-8')).hexdigest()[:8]
    if s.split('.')[0].lower() in _WIN_RESERVED:
        s += '_'
    return s or '_'


def make_slugs(names):
    """name -> file name (without .html); unique even on case-insensitive
    file systems (macOS / Windows checkouts)."""
    base = {}
    groups = collections.defaultdict(list)
    for n in names:
        b = slug_base(n)
        base[n] = b
        groups[b.lower()].append(n)
    out = {}
    for n, b in base.items():
        g = groups[b.lower()]
        if len(g) > 1 and b != b.lower():
            b = '%s-%s' % (b, sha6(n))
        out[n] = b
    return out


def version_key(v):
    out = []
    for p in re.split(r'[.]', v or '0'):
        try:
            out.append(int(p))
        except ValueError:
            out.append(0)
    return out


def group_key(name, depth):
    s = name.lstrip(':')
    k = []
    for i in range(depth):
        if i < len(s):
            c = s[i].lower()
            k.append(c if (c.isalnum() and c.isascii()) or c == '_' else '-')
        else:
            k.append('-')
    return ''.join(k)


def split_pages(items, namef, limit=1000, maxdepth=24):
    """Split a sorted list into pages keyed by name prefix so that no page is
    huge (old browsers choke on multi-megabyte documents).  Neighbouring small
    groups that share the first character are merged again; a group that
    cannot be split by prefix is cut into numbered chunks."""
    fine = []

    def rec(lst, depth):
        groups = collections.OrderedDict()
        for it in lst:
            groups.setdefault(group_key(namef(it), depth), []).append(it)
        for k in sorted(groups):
            g = groups[k]
            if len(g) <= limit:
                fine.append((k, g))
                continue
            # find the next prefix length at which the group really splits
            d = depth + 1
            while d <= maxdepth and len(set(group_key(namef(i), d) for i in g)) < 2:
                d += 1
            if d <= maxdepth:
                rec(g, d)
            else:
                for n in range(0, len(g), limit):
                    fine.append((k if n == 0 else '%s.%d' % (k, n // limit + 1), g[n:n + limit]))
    rec(items, 1)
    merged = []
    for key, g in fine:
        if merged and merged[-1][0][:1] == key[:1] and len(merged[-1][1]) + len(g) <= limit:
            merged[-1] = (merged[-1][0], merged[-1][1] + g)
        else:
            merged.append((key, list(g)))
    return merged


def write(path, text):
    d = os.path.dirname(path)
    if not os.path.isdir(d):
        os.makedirs(d)
    with open(path, 'w', encoding='ascii', newline='\n') as f:
        f.write(text)


class Block(object):
    """Lines of a C-like listing with right-aligned // comments."""

    def __init__(self):
        self.lines = []

    def add(self, indent, html, comment=None):
        self.lines.append((indent, html, comment))

    def render(self):
        widths = []
        for ind, html, com in self.lines:
            widths.append(ind * 4 + vlen(html))
        col = 0
        for w, (ind, html, com) in zip(widths, self.lines):
            if com is not None and w <= 74:
                col = max(col, w)
        col = max(col + 2, 40)
        out = []
        for w, (ind, html, com) in zip(widths, self.lines):
            line = '    ' * ind + html
            if com is not None:
                line += ' ' * max(col - w, 1) + com
            out.append(line.rstrip())
        return '\n'.join(out)


# --------------------------------------------------------------------------
# one kernel
# --------------------------------------------------------------------------
class Entry(object):
    __slots__ = ('kind', 'name', 'variants', 'file', 'dir', 'size', 'used_in')

    def __init__(self, kind, name, variants):
        self.kind = kind
        self.name = name
        self.variants = variants
        self.file = None
        self.dir = KIND_DIR[kind]
        self.size = None
        self.used_in = set()

    @property
    def key(self):
        return (REFKIND[self.kind], self.name)


class Kernel(object):
    def __init__(self, data, cfg):
        self.data = data
        self.info = data['kernel']
        self.cfg = cfg
        self.base_types = data.get('base_types', {})
        self.entries = collections.OrderedDict()
        for kind, name, variants in data['types']:
            e = Entry(kind, name, variants)
            self.entries[e.key] = e
        self.macos = self.info.get('macos') or '?'
        self.build = self.info.get('build') or '?'
        self.ver_dir = '%s_%s' % (self.macos, self.build)
        self.file = self.info['file']
        self.soc = self.info.get('soc') or '?'
        self.variant = self.info.get('variant') or ''
        self.src_tree = None
        self.xnu = self.info.get('xnu')

    # labels ------------------------------------------------------------------
    @property
    def macos_label(self):
        return 'macOS %s (%s)' % (self.macos, self.build)

    @property
    def soc_label(self):
        return self.soc.upper() if self.soc.startswith('t') else self.soc

    @property
    def short_label(self):
        v = '' if self.variant == 'release' else ' ' + self.variant
        return self.soc_label + v

    # sizes -------------------------------------------------------------------
    def sizeof(self, t, depth=0):
        if depth > 40 or not t:
            return None
        k = t[0]
        if k == 'b':
            bt = self.base_types.get(t[1])
            return bt[0] if bt else None
        if k in ('p', 'r', 'rr'):
            return POINTER_SIZE
        if k == 'm':
            return POINTER_SIZE * (2 if self.peel(t[2])[0] == 'f' else 1)
        if k in QUALS:
            return self.sizeof(t[-1], depth + 1)
        if k == 'a':
            es = self.sizeof(t[1], depth + 1)
            if es is None:
                return None
            n = 1
            for d in t[2]:
                if d < 0:
                    return 0
                n *= d
            return es * n
        if k == 's':
            return t[2][0] if t[2] else None
        if k == 'n':
            e = self.entries.get((t[1], t[2]))
            if e is None or not e.variants:
                return None
            b = e.variants[0]['b']
            if e.kind == 'typedef':
                return self.sizeof(b, depth + 1)
            return b[0]
        return None

    @staticmethod
    def peel(t):
        while t and t[0] in QUALS:
            t = t[-1]
        return t

    def compute_sizes(self):
        for e in self.entries.values():
            if not e.variants:
                continue
            b = e.variants[0]['b']
            if e.kind == 'typedef':
                e.size = self.sizeof(b)
            else:
                e.size = b[0]

    # references ----------------------------------------------------------------
    def _refs(self, t, out):
        stack = [t]
        while stack:
            t = stack.pop()
            if not t:
                continue
            k = t[0]
            if k == 'n':
                out.add((t[1], t[2]))
            elif k in ('p', 'r', 'rr', 'c', 'vo', 're', 'at'):
                stack.append(t[1])
            elif k == 'pa':
                stack.append(t[5])
            elif k == 'a':
                stack.append(t[1])
            elif k == 'f':
                stack.append(t[1])
                stack.extend(t[2])
            elif k == 'm':
                stack.append(t[1])
                stack.append(t[2])
            elif k == 's' and t[2]:
                self._body_refs(t[1], t[2], out)

    def _body_refs(self, kind, b, out):
        if kind == 'typedef':
            self._refs(b, out)
        elif kind == 'enum':
            if b[2]:
                self._refs(b[2], out)
        else:
            for m in b[1]:
                self._refs(m[1], out)
            for base in b[2]:
                self._refs(base[0], out)
            for st in b[3]:
                self._refs(st[1], out)

    def compute_used_in(self):
        for e in self.entries.values():
            refs = set()
            for v in e.variants:
                self._body_refs(e.kind, v['b'], refs)
            refs.discard(e.key)
            for r in refs:
                t = self.entries.get(r)
                if t is not None:
                    t.used_in.add(e.key)

    # links ---------------------------------------------------------------------
    def type_href(self, e, prefix):
        return '%s%s/%s.html' % (prefix, e.dir, e.file)

    def name_link(self, refkind, name, prefix, bold=False):
        e = self.entries.get((refkind, name))
        text = esc(name)
        if bold:
            text = '<b>' + text + '</b>'
        if e is None:
            return refkind, text
        return e.kind, '<a href="%s">%s</a>' % (self.type_href(e, prefix), text)

    # declarations --------------------------------------------------------------
    def base_html(self, t, prefix):
        k = t[0]
        if k == 'v':
            return 'void'
        if k == 'b':
            return esc(t[1])
        if k == 'n':
            kind, link = self.name_link(t[1], t[2], prefix)
            if kind == 'typedef':
                return link
            return kind + ' ' + link
        if k == 's':
            if t[2] is None:
                return t[1] + ' /*incomplete*/'
            return t[1] + ' {...}'
        return '/*unknown type*/ int'

    def qual_html(self, t):
        k = t[0]
        if k == 'pa':
            key = PTRAUTH_KEYS.get(t[1], str(t[1]))
            extra = ''.join(',&quot;%s&quot;' % esc(f) for f in t[4])
            return '__ptrauth(%s,%d,%s%s)' % (key, t[2], hx(t[3]), extra)
        return QUAL_WORD[k]

    def split(self, t, inner, prefix):
        """Split a type into (qualifiers, innermost type, declarator html)."""
        quals = []
        while True:
            k = t[0]
            if k in PTRSYM:
                target = t[1]
                d = PTRSYM[k] + inner
                if self.peel(target)[0] in ('a', 'f'):
                    d = '(' + d + ')'
                inner = d
                t = target
                continue
            if k == 'm':
                cls = t[1]
                if cls[0] == 'n':
                    _kind, cl = self.name_link(cls[1], cls[2], prefix)
                else:
                    cl = self.base_html(cls, prefix)
                d = cl + '::*' + inner
                if self.peel(t[2])[0] in ('a', 'f'):
                    d = '(' + d + ')'
                inner = d
                t = t[2]
                continue
            if k == 'a':
                dims = ''.join(('[%d]' % n) if n >= 0 else '[]' for n in t[2])
                if t[3]:
                    quals.append('/*vector*/')
                inner = inner + dims
                t = t[1]
                continue
            if k == 'f':
                inner = inner + '(' + self.params_html(t[2], t[3], t[4], prefix) + ')'
                t = t[1]
                continue
            if k in QUALS:
                q = self.qual_html(t)
                target = t[-1]
                if self.peel(target)[0] in ('p', 'r', 'rr', 'm'):
                    inner = q + (' ' + inner if inner else '')
                else:
                    quals.append(q)
                t = target
                continue
            return quals, t, inner

    def decl_inline(self, t, inner, prefix):
        quals, base, d = self.split(t, inner, prefix)
        s = ' '.join(quals + [self.base_html(base, prefix)])
        if d:
            s += ' ' + d
        return s

    def params_html(self, params, va, proto, prefix):
        ps = [self.decl_inline(p, '', prefix) for p in params]
        if va:
            ps.append('...')
        if not ps:
            return 'void' if proto else ''
        return ', '.join(ps)

    def anon_direct(self, t):
        """True if t reaches an anonymous struct/union without a pointer."""
        while t:
            k = t[0]
            if k in QUALS:
                t = t[-1]
            elif k == 'a':
                t = t[1]
            else:
                return k == 's'
        return False

    def off_comment(self, bits, bsz, t):
        if bsz:
            unit = self.sizeof(t) or 1
            ub = unit * 8
            start = (bits // ub) * ub
            if bits + bsz > start + ub:
                start = (bits // 8) * 8
            lo = bits - start
            if bsz == 1:
                return '//%s bit %d' % (hx(start // 8), lo)
            return '//%s bits %d-%d' % (hx(start // 8), lo, lo + bsz - 1)
        if bits % 8:
            return '//%s bit %d' % (hx(bits // 8), bits % 8)
        return '//' + hx(bits // 8)

    def render_member(self, blk, m, indent, base_bits, prefix):
        name, t, boff, bsz = m
        bits = base_bits + boff
        quals, base, d = self.split(t, esc(name) if name else '', prefix)
        if bsz:
            d = (d + ':' if d else ':') + str(bsz)
        com = self.off_comment(bits, bsz, t)
        if base[0] == 's' and base[2] is not None:
            q = ' '.join(quals) + ' ' if quals else ''
            if base[1] == 'enum':
                self.render_enum(blk, q + 'enum', None, base[2], indent, tail=d, tail_comment=com)
            else:
                inner_base = bits if self.anon_direct(t) else 0
                self.render_record(blk, q + base[1], None, base[2], indent, inner_base, prefix,
                                   tail=d, tail_comment=com)
            return
        html = ' '.join(quals + [self.base_html(base, prefix)])
        if d:
            html += ' ' + d
        blk.add(indent, html + ';', com)

    def base_spec(self, b, prefix):
        bt, _off, virt, acc = b
        words = []
        if acc == 1:
            words.append('public')
        elif acc == 2:
            words.append('protected')
        elif acc == 3:
            words.append('private')
        if virt:
            words.append('virtual')
        if bt[0] == 'n':
            words.append(self.name_link(bt[1], bt[2], prefix)[1])
        else:
            words.append(self.base_html(bt, prefix))
        return ' '.join(words)

    def render_record(self, blk, kw, name_html, body, indent, base_bits, prefix,
                      tail=None, tail_comment=None):
        _size, members, bases, statics = body[0], body[1], body[2], body[3]
        head = kw + (' ' + name_html if name_html else '')
        if bases:
            head += ' : ' + ', '.join(self.base_spec(b, prefix) for b in bases)
        blk.add(indent, head)
        blk.add(indent, '{')
        for b in bases:
            blk.add(indent + 1, '/* base class */ ' + self.decl_inline(b[0], '', prefix) + ';',
                    self.off_comment(base_bits + b[1] * 8, 0, None))
        for m in members:
            self.render_member(blk, m, indent + 1, base_bits, prefix)
        if statics:
            if members or bases:
                blk.add(0, '')
            for sname, st in statics:
                blk.add(indent + 1, 'static ' + self.decl_inline(st, esc(sname or ''), prefix) + ';')
        blk.add(indent, '}' + (' ' + tail if tail else '') + ';', tail_comment)

    def render_enum(self, blk, kw, name_html, body, indent, tail=None, tail_comment=None, prefix=''):
        _size, vals, under, is_class = body
        head = kw + (' class' if is_class else '') + (' ' + name_html if name_html else '')
        if under and (is_class or tuple(under) not in (('b', 'unsigned int'), ('b', 'int'))):
            head += ' : ' + self.decl_inline(under, '', prefix)
        blk.add(indent, head)
        blk.add(indent, '{')
        n = len(vals)
        for i, (vn, v) in enumerate(vals):
            sep = ',' if i < n - 1 else ''
            com = ('//' + hx(v)) if isinstance(v, int) and v >= 10 else None
            blk.add(indent + 1, '%s = %s%s' % (esc(vn), v, sep), com)
        blk.add(indent, '}' + (' ' + tail if tail else '') + ';', tail_comment)

    def render_definition(self, e, v, prefix):
        blk = Block()
        b = v['b']
        name_html = '<b>' + esc(e.name) + '</b>'
        if e.kind == 'typedef':
            size = self.sizeof(b)
            if size is not None:
                blk.add(0, '//%s bytes (sizeof)' % hx(size))
            quals, base, d = self.split(b, name_html, prefix)
            if base[0] == 's' and base[2] is not None:
                q = ' '.join(quals) + ' ' if quals else ''
                if base[1] == 'enum':
                    self.render_enum(blk, 'typedef ' + q + 'enum', None, base[2], 0, tail=d, prefix=prefix)
                else:
                    self.render_record(blk, 'typedef ' + q + base[1], None, base[2], 0, 0, prefix, tail=d)
            else:
                html = 'typedef ' + ' '.join(quals + [self.base_html(base, prefix)])
                blk.add(0, html + ' ' + d + ';')
        elif e.kind == 'enum':
            if b[0] is not None:
                blk.add(0, '//%s bytes (sizeof)' % hx(b[0]))
            self.render_enum(blk, 'enum', name_html, b, 0, prefix=prefix)
        else:
            if b[0] is not None:
                blk.add(0, '//%s bytes (sizeof)' % hx(b[0]))
            self.render_record(blk, e.kind, name_html, b, 0, 0, prefix)
        return blk.render()

    def method_line(self, e, m, prefix):
        short = e.name.split('::')[-1].split('<')[0]
        mname = m['n']
        ps = []
        for pn, pt in m['p']:
            ps.append(self.decl_inline(pt, esc(pn) if pn else '', prefix))
        if m['va']:
            ps.append('...')
        inner = '<b>' + esc(mname) + '</b>(' + ', '.join(ps) + ')'
        if m.get('c'):
            inner += ' const'
        if mname == short or mname == '~' + short:
            s = inner
        else:
            s = self.decl_inline(m['r'], inner, prefix)
        words = []
        if m.get('st'):
            words.append('static')
        if m.get('virt'):
            words.append('virtual')
        if words:
            s = ' '.join(words) + ' ' + s
        if m.get('virt') == 2:
            s += ' = 0'
        return s + ';'

    def render_methods(self, e, v, prefix):
        ms = v.get('m') or []
        if not ms:
            return None
        virt = [m for m in ms if m.get('vi') is not None]
        other = [m for m in ms if m.get('vi') is None]
        virt.sort(key=lambda m: m['vi'])
        blk = Block()
        if virt:
            blk.add(0, '//virtual member functions declared in this class, in vtable order')
            for m in virt:
                blk.add(0, self.method_line(e, m, prefix),
                        '//vtable+%s' % hx(m['vi'] * POINTER_SIZE)
                        + (' (implicit)' if m.get('art') else ''))
        if other:
            if virt:
                blk.add(0, '')
            blk.add(0, '//other member functions declared in this class')
            for m in other:
                blk.add(0, self.method_line(e, m, prefix), '//implicit' if m.get('art') else None)
        return blk.render()

    def func_proto(self, f, prefix):
        ps = [self.decl_inline(pt, esc(pn) if pn else '', prefix) for pn, pt in f['p']]
        if f.get('va'):
            ps.append('...')
        params = ', '.join(ps) if ps else ('' if f.get('kr') else 'void')
        inner = '<b>' + esc(f['n']) + '</b>(' + params + ')'
        if f.get('c'):
            inner += ' const'
        s = self.decl_inline(f['r'], inner, prefix)
        if not f.get('x') and not f.get('m'):
            s = 'static ' + s
        if f.get('nr'):
            s = '__attribute__((noreturn)) ' + s
        return s + ';'

    def var_decl(self, v, prefix):
        s = self.decl_inline(v['t'], '<b>' + esc(v['n']) + '</b>', prefix)
        if not v.get('x'):
            s = 'static ' + s
        if 'cv' in v:
            s += ' = %s' % v['cv']
        return s + ';'


# --------------------------------------------------------------------------
# site
# --------------------------------------------------------------------------
class Site(object):
    def __init__(self, cfg, kernels, out_dir, trees):
        self.cfg = cfg
        self.kernels = kernels
        self.out = out_dir
        self.trees = trees
        self.title = cfg.get('site_title', 'XNU Vergilius Project')
        self.repo = cfg.get('source_repo', 'https://github.com/apple-oss-distributions/xnu')
        self.socs = cfg.get('socs', {})
        self.generated = time.strftime('%Y-%m-%d', time.gmtime())
        self.files_written = 0

    # page chrome ---------------------------------------------------------------
    def page(self, title, body, to_root, crumbs=None):
        nav = ['<a href="%sindex.html">%s</a>' % (to_root, esc(self.title))]
        for text, href in (crumbs or []):
            if href:
                nav.append('<a href="%s">%s</a>' % (href, text))
            else:
                nav.append(text)
        head = ' &gt; '.join(nav)
        foot = ('<hr>\n<small><a href="%sindex.html">Home</a> | <a href="%sabout.html">About / how to read</a>'
                ' | Generated %s from Apple Kernel Debug Kit debug symbols.</small>'
                % (to_root, to_root, self.generated))
        return (DOCTYPE + '\n<html>\n<head>\n'
                '<meta http-equiv="Content-Type" content="text/html; charset=utf-8">\n'
                '<title>' + esc(title) + '</title>\n</head>\n'
                '<body bgcolor="#FFFFFF" text="#000000" link="#0000EE" vlink="#551A8B" alink="#FF0000">\n'
                + head + '\n<hr>\n' + body + '\n' + foot + '\n</body>\n</html>\n')

    def emit(self, rel, html):
        write(os.path.join(self.out, rel), html)
        self.files_written += 1

    def soc_desc(self, soc):
        return self.socs.get(soc, '')

    # source links -------------------------------------------------------------
    def source_html(self, k, decl):
        if not decl:
            return None
        path, line = decl[0], decl[1]
        url_path = self.resolve_source(k, path)
        if url_path and k.xnu:
            return '<a href="%s/blob/%s/%s#L%s">%s</a>' % (self.repo, esc(k.xnu), esc(url_path), line,
                                                          esc('%s:%s' % (url_path, line)))
        return esc('%s:%s' % (path, line))

    def resolve_source(self, k, path):
        tree = self.trees.get(k.xnu)
        if path.startswith(('BUILD/', 'SDK/')) or path.startswith('/'):
            return None
        if tree is None:
            if path.startswith('EXPORT_HDRS/'):
                return None
            return path
        if path in tree['set']:
            return path
        if path.startswith('EXPORT_HDRS/'):
            rest = path[len('EXPORT_HDRS/'):]
            if rest in tree['set']:
                return rest
            parts = rest.split('/')
            if len(parts) > 2 and parts[0] == parts[1]:
                cand = '/'.join([parts[0]] + parts[2:])
                if cand in tree['set']:
                    return cand
            base = parts[-1]
            cands = [p for p in tree['by_base'].get(base, []) if p.startswith(parts[0] + '/')]
            if len(cands) == 1:
                return cands[0]
        return None

    # building -----------------------------------------------------------------
    def build(self):
        all_names = collections.defaultdict(set)
        for k in self.kernels:
            for e in k.entries.values():
                all_names[e.dir].add(e.name)
        slugs = dict((d, make_slugs(names)) for d, names in all_names.items())
        for k in self.kernels:
            for e in k.entries.values():
                e.file = slugs[e.dir][e.name]
            k.compute_sizes()
            k.compute_used_in()
        self.write_home()
        self.write_about()
        versions = collections.OrderedDict()
        for k in self.kernels:
            versions.setdefault(k.ver_dir, []).append(k)
        for vd, ks in versions.items():
            self.write_version_index(vd, ks)
        for k in self.kernels:
            t0 = time.time()
            self.write_kernel(k)
            sys.stderr.write('  %s/%s: done (%.1fs)\n' % (k.ver_dir, k.file, time.time() - t0))

    # home ------------------------------------------------------------------------
    def soc_columns(self):
        present = []
        for k in self.kernels:
            if k.soc not in present:
                present.append(k.soc)
        order = list(self.socs.keys())
        return sorted(present, key=lambda s: (order.index(s) if s in order else len(order), present.index(s)))

    def write_home(self):
        cfg = self.cfg
        body = ['<h1>%s</h1>' % esc(self.title)]
        body.append('<p>%s</p>' % esc(cfg.get('site_description', '')))
        body.append('<p>Pick a macOS version and a kernel (one per SoC family). Every kernel has its own '
                    'pages for structures, unions, enumerations, typedefs, C++ classes, functions, '
                    'global variables and symbols. Each type page links to the same type in the other '
                    'kernels and says whether the layout changed.</p>')
        cols = self.soc_columns()
        versions = collections.OrderedDict()
        for k in sorted(self.kernels, key=lambda k: version_key(k.macos), reverse=True):
            versions.setdefault(k.ver_dir, []).append(k)
        body.append('<h2>Kernels</h2>')
        body.append('<table summary="Kernels by macOS version and SoC" border="1" cellpadding="4" cellspacing="0">')
        row = ['<th>macOS version</th><th>XNU</th>']
        for soc in cols:
            desc = self.soc_desc(soc)
            row.append('<th>%s%s</th>' % (esc(soc.upper() if soc.startswith('t') else soc),
                                          ('<br><small>%s</small>' % esc(desc)) if desc else ''))
        body.append('<tr>' + ''.join(row) + '</tr>')
        for vd, ks in versions.items():
            k0 = ks[0]
            row = ['<td><a href="%s/index.html">%s</a></td><td>%s</td>'
                   % (vd, esc(k0.macos_label), esc(k0.xnu or '?'))]
            for soc in cols:
                cell = [k for k in ks if k.soc == soc]
                if cell:
                    row.append('<td>%s</td>' % '<br>'.join(
                        '<a href="%s/%s/index.html">%s</a>' % (vd, esc(k.file), esc(k.file)) for k in cell))
                else:
                    row.append('<td>-</td>')
            body.append('<tr>' + ''.join(row) + '</tr>')
        body.append('</table>')
        body.append('<h2>By SoC</h2>\n<ul>')
        for soc in cols:
            ks = [k for k in self.kernels if k.soc == soc]
            ks.sort(key=lambda k: version_key(k.macos))
            links = ', '.join('<a href="%s/%s/index.html">%s</a>' % (k.ver_dir, esc(k.file), esc(k.macos_label))
                              for k in ks)
            desc = self.soc_desc(soc)
            body.append('<li><b>%s</b>%s: %s</li>' % (esc(soc.upper() if soc.startswith('t') else soc),
                                                      (' (%s)' % esc(desc)) if desc else '', links))
        body.append('</ul>')
        body.append('<h2>Notes</h2>\n<ul>')
        body.append('<li>All data comes from the DWARF debug information in the KDK <tt>.dSYM</tt> bundles. '
                    'Nothing is hand-written, so names, sizes and offsets are exactly what the compiler '
                    'produced for that kernel.</li>')
        body.append('<li>This site is plain HTML 4.01 without CSS or JavaScript, so it works in very old '
                    'and text-mode browsers. To search, open an index page and use your browser\'s '
                    '<i>Find</i> command.</li>')
        body.append('<li>Inspired by the <a href="https://www.vergiliusproject.com/">Vergilius Project</a> '
                    'for Windows kernels; not affiliated with it or with Apple.</li>')
        body.append('<li><a href="about.html">About / how to read the listings</a></li>')
        body.append('</ul>')
        self.emit('index.html', self.page(self.title, '\n'.join(body), ''))

    def write_about(self):
        b = []
        b.append('<h1>About %s</h1>' % esc(self.title))
        b.append('<p>This site lists what the debug symbols of the macOS kernel (XNU) contain, one copy per '
                 'macOS build and kernel, in the spirit of the '
                 '<a href="https://www.vergiliusproject.com/">Vergilius Project</a> for Windows (this site is '
                 'not affiliated with it or with Apple). The data is '
                 'extracted from the DWARF information in Apple\'s Kernel Debug Kits '
                 '(<tt>/Library/Developer/KDKs/KDK_*.kdk/System/Library/Kernels/kernel.*.dSYM</tt>) by '
                 'a small dependency-free Python script.</p>')
        b.append('<h2>How to read a type listing</h2>')
        b.append('<pre>\n'
                 '//0x10 bytes (sizeof)                   &lt;- size of the whole type\n'
                 'struct <b>example</b>\n'
                 '{\n'
                 '    struct proc *p;                    //0x0   &lt;- byte offset from the start\n'
                 '    uint32_t flag:1;                   //0x8 bit 0\n'
                 '    uint32_t state:3;                  //0x8 bits 1-3\n'
                 '    union\n'
                 '    {                                  &lt;- anonymous members are shown inline,\n'
                 '        int a;                         //0xc   with offsets from the outer type\n'
                 '        float b;                       //0xc\n'
                 '    };                                 //0xc\n'
                 '};\n'
                 '</pre>')
        b.append('<ul>')
        b.append('<li>Offsets are always counted from the start of the type on the page, including '
                 'members of nested anonymous structs and unions.</li>')
        b.append('<li>Bit-fields show the offset of their storage unit (the size of the declared type) '
                 'and the bit numbers inside it, counting from the least significant bit.</li>')
        b.append('<li><tt>__ptrauth(KEY,ADDR,DISC)</tt> marks an arm64e pointer-authentication qualifier: '
                 'KEY is the key (IA, IB, DA, DB), ADDR is 1 when the storage address is mixed into the '
                 'discriminator, DISC is the constant extra discriminator.</li>')
        b.append('<li>C++ classes show base classes as <tt>/* base class */</tt> lines, static data members '
                 'after the fields, and a second listing with the member functions the class declares '
                 '(inherited ones are on the base class pages). Virtual functions are sorted by vtable '
                 'slot; <tt>//vtable+0x..</tt> is the byte offset of the slot from the address the '
                 'object\'s vtable pointer points to (the Itanium ABI offset-to-top and RTTI entries sit '
                 'just before it).</li>')
        b.append('<li>When a name has more than one definition in the same kernel (for example a header '
                 'that is compiled differently in C and C++ files) every definition is shown, most common '
                 'first, with the compile units it came from.</li>')
        b.append('<li>"Declaration only" means the debug information never contains the body of that type '
                 '(an opaque type).</li>')
        b.append('<li>The C type <tt>_Bool</tt> is shown as <tt>bool</tt>, and <tt>struct X</tt> and '
                 '<tt>class X</tt> are treated as the same type, so that C and C++ copies of the same '
                 'header compare equal.</li>')
        b.append('<li>Functions marked <tt>//inline</tt> have no out-of-line copy in the kernel: they only '
                 'exist inlined into their callers. Addresses are unslid (as linked in the KDK kernel).</li>')
        b.append('<li>Source locations link to Apple\'s public <a href="%s">xnu</a> repository at the tag '
                 'that matches the kernel. The public sources can differ slightly from what Apple '
                 'built, so line numbers can be off by a few lines.</li>' % esc(self.repo))
        b.append('</ul>')
        b.append('<h2>Browser compatibility</h2>')
        b.append('<p>Pages use HTML 4.01 Transitional with presentational attributes only: no style sheets, '
                 'no scripts, no frames, no images, and only ASCII characters. Every link is relative and '
                 'ends in a file name, so a downloaded copy of the site can be browsed from disk '
                 '(<tt>file://</tt>) with any browser.</p>')
        self.emit('about.html', self.page('About - ' + self.title, '\n'.join(b), '', [('About', None)]))

    def write_version_index(self, vd, ks):
        k0 = ks[0]
        b = ['<h1>%s</h1>' % esc(k0.macos_label)]
        b.append('<p>XNU: %s</p>' % esc(k0.xnu or '?'))
        b.append('<table summary="Kernels of this macOS version" border="1" cellpadding="4" cellspacing="0">')
        b.append('<tr><th>Kernel</th><th>SoC</th><th>Board configuration</th><th>Types</th>'
                 '<th>Functions</th><th>Variables</th></tr>')
        for k in ks:
            info = k.info
            b.append('<tr><td><a href="%s/index.html">%s</a></td><td>%s%s</td><td>%s</td><td>%d</td>'
                     '<td>%d</td><td>%d</td></tr>'
                     % (esc(k.file), esc(k.file), esc(k.soc_label),
                        ('<br><small>%s</small>' % esc(self.soc_desc(k.soc))) if self.soc_desc(k.soc) else '',
                        esc(', '.join(info.get('board_config') or []) or '-'),
                        len(k.entries), len(k.data['functions']), len(k.data['variables'])))
        b.append('</table>')
        self.emit(vd + '/index.html', self.page(k0.macos_label + ' - ' + self.title, '\n'.join(b), '../',
                                                [(esc(k0.macos_label), None)]))

    # one kernel ---------------------------------------------------------------
    def crumbs(self, k, to_kernel, extra=None):
        c = [(esc(k.macos_label), to_kernel + '../index.html'),
             (esc(k.file), to_kernel + 'index.html')]
        if extra:
            c.extend(extra)
        return c

    def write_kernel(self, k):
        base = '%s/%s/' % (k.ver_dir, k.file)
        self.write_kernel_index(k, base)
        self.write_type_indexes(k, base)
        for e in k.entries.values():
            self.write_type_page(k, e, base)
        self.write_functions(k, base)
        self.write_variables(k, base)
        self.write_symbols(k, base)

    def kernel_title(self, k):
        return '%s %s' % (k.macos_label, k.file)

    def write_kernel_index(self, k, base):
        info = k.info
        counts = collections.Counter(e.kind for e in k.entries.values())
        b = ['<h1>%s<br>%s</h1>' % (esc(k.macos_label), esc(k.file))]
        b.append('<table summary="Kernel information" border="0" cellpadding="2" cellspacing="0">')
        rows = [
            ('Version', esc(info.get('version_string') or '?')),
            ('SoC', esc(k.soc_label) + ((' - ' + esc(self.soc_desc(k.soc))) if self.soc_desc(k.soc) else '')),
            ('Board configuration', esc(', '.join(info.get('board_config') or []) or '-')),
            ('CPU / arch', esc('%s / %s' % (info.get('mcpu') or '?', info.get('arch') or '?'))),
            ('Kernel UUID', '<tt>%s</tt>' % esc(info.get('uuid') or '?')),
            ('__TEXT base', '<tt>%s</tt>' % (hx(info['text_base']) if info.get('text_base') else '?')),
            ('Compiler', esc(info.get('producer') or '?')),
            ('SDK', esc(info.get('sdk') or '?')),
            ('Debug info', 'DWARF %s, %s compile units' % (
                esc('/'.join(str(x) for x in info.get('dwarf_versions') or [])), info.get('units'))),
            ('KDK', esc(info.get('kdk') or '?')),
        ]
        if k.xnu:
            rows.append(('Source', '<a href="%s/tree/%s">%s</a> (public release)' % (self.repo, esc(k.xnu), esc(k.xnu))))
        for a, v in rows:
            b.append('<tr><td valign="top"><b>%s:</b></td><td>%s</td></tr>' % (a, v))
        b.append('</table>')
        b.append('<h2>Browse</h2>\n<ul>')
        for kind in KIND_ORDER:
            if counts.get(kind):
                b.append('<li><a href="%s">%s</a> (%d)</li>' % (KIND_INDEX[kind], KIND_TITLE[kind], counts[kind]))
        b.append('<li><a href="alltypes.html">All types on one page</a> (%d) - handy for your browser\'s Find</li>'
                 % len(k.entries))
        b.append('<li><a href="functions/index.html">Functions</a> (%d)</li>' % len(k.data['functions']))
        b.append('<li><a href="variables/index.html">Global variables</a> (%d)</li>' % len(k.data['variables']))
        b.append('<li><a href="symbols/index.html">Symbols</a> (%d, from the symbol table)</li>' % len(k.data['symbols']))
        b.append('</ul>')
        others = [o for o in self.kernels if o is not k]
        if others:
            b.append('<h2>Other kernels</h2>\n<ul>')
            for o in others:
                b.append('<li><a href="../../%s/%s/index.html">%s %s</a></li>'
                         % (o.ver_dir, esc(o.file), esc(o.macos_label), esc(o.file)))
            b.append('</ul>')
        self.emit(base + 'index.html', self.page(self.kernel_title(k) + ' - ' + self.title, '\n'.join(b),
                                                 '../../', self.crumbs(k, '')[:1] + [(esc(k.file), None)]))

    def letter_of(self, name):
        c = name[:1]
        if c == '_':
            return '_'
        if c.isalpha() and c.isascii():
            return c.upper()
        return '#'

    def type_list_html(self, entries, with_kind):
        # entries sorted by name; returns (letter bar, listing)
        letters = []
        lines = []
        cur = None
        for e in entries:
            L = self.letter_of(e.name)
            if L != cur:
                cur = L
                letters.append(L)
                anchor = 'L_' + ('us' if L == '_' else ('num' if L == '#' else L))
                lines.append('<a name="%s"></a><b>%s</b>' % (anchor, esc(L)))
            size = hx(e.size) if e.size is not None else ('-' if e.variants else 'decl')
            kind = (e.kind.ljust(8)) if with_kind else ''
            extra = ''
            if not e.variants:
                extra = '  (declaration only)'
            elif len(e.variants) > 1:
                extra = '  (%d definitions)' % len(e.variants)
            lines.append('%s%-8s  <a href="%s/%s.html">%s</a>%s'
                         % (kind, size, e.dir, e.file, esc(e.name), extra))
        bar = ' '.join('<a href="#%s">%s</a>' % ('L_' + ('us' if L == '_' else ('num' if L == '#' else L)), esc(L))
                       for L in letters)
        return bar, '<pre>\n' + '\n'.join(lines) + '\n</pre>'

    def write_type_indexes(self, k, base):
        by_kind = collections.defaultdict(list)
        for e in k.entries.values():
            by_kind[e.kind].append(e)
        sortkey = lambda e: (e.name.lower(), e.name)
        for kind in KIND_ORDER:
            lst = sorted(by_kind.get(kind, []), key=sortkey)
            if not lst:
                continue
            bar, listing = self.type_list_html(lst, False)
            b = ['<h1>%s</h1>' % KIND_TITLE[kind],
                 '<p>%s, %s: %d entries. Columns: size (sizeof), name.</p>'
                 % (esc(k.macos_label), esc(k.file), len(lst)),
                 '<p>' + bar + '</p>', listing]
            self.emit(base + KIND_INDEX[kind],
                      self.page('%s - %s' % (KIND_TITLE[kind], self.kernel_title(k)), '\n'.join(b), '../../',
                                self.crumbs(k, '') + [(KIND_TITLE[kind], None)]))
        lst = sorted(k.entries.values(), key=sortkey)
        bar, listing = self.type_list_html(lst, True)
        b = ['<h1>All types</h1>',
             '<p>%s, %s: %d entries. Columns: kind, size (sizeof), name.</p>'
             % (esc(k.macos_label), esc(k.file), len(lst)),
             '<p>' + bar + '</p>', listing]
        self.emit(base + 'alltypes.html',
                  self.page('All types - ' + self.kernel_title(k), '\n'.join(b), '../../',
                            self.crumbs(k, '') + [('All types', None)]))

    def versions_table(self, k, e):
        rows = []
        cur_h = e.variants[0]['h'] if e.variants else None
        for o in self.kernels:
            oe = o.entries.get(e.key)
            label = '%s %s' % (esc(o.macos_label), esc(o.short_label))
            if o is k:
                rows.append('<tr><td><b>%s</b></td><td>%s</td><td>(this page)</td></tr>'
                            % (label, hx(e.size) if e.size is not None else '-'))
                continue
            if oe is None:
                rows.append('<tr><td>%s</td><td>-</td><td>not present</td></tr>' % label)
                continue
            if not oe.variants or not e.variants:
                state = 'declaration only' if not oe.variants else 'defined'
            elif oe.variants[0]['h'] == cur_h:
                state = 'identical'
            else:
                state = '<b>different</b>'
            href = '../../../%s/%s/%s/%s.html' % (o.ver_dir, esc(o.file), oe.dir, oe.file)
            rows.append('<tr><td><a href="%s">%s</a></td><td>%s</td><td>%s</td></tr>'
                        % (href, label, hx(oe.size) if oe.size is not None else '-', state))
        return ('<table summary="This type in other kernels" border="1" cellpadding="3" cellspacing="0">\n'
                '<tr><th>Kernel</th><th>Size</th><th>Compared with this page</th></tr>\n'
                + '\n'.join(rows) + '\n</table>')

    def write_type_page(self, k, e, base):
        prefix = '../'
        title = '%s %s' % (e.kind, e.name)
        b = ['<h1>%s</h1>' % esc(title)]
        b.append('<p>%s, <a href="../index.html">%s</a>' % (esc(k.macos_label), esc(k.file))
                 + (' (%s)' % esc(k.info.get('config')) if k.info.get('config') else '') + '</p>')
        if not e.variants:
            b.append('<p><b>Declaration only.</b> The debug information of this kernel only contains a '
                     'forward declaration of this type (it is opaque here).</p>')
            b.append('<pre>%s %s;</pre>' % (e.kind, '<b>' + esc(e.name) + '</b>'))
        else:
            if len(e.variants) > 1:
                b.append('<p>This name has <b>%d different definitions</b> in this kernel. All of them are '
                         'listed below, the most common one first.</p>' % len(e.variants))
            for i, v in enumerate(e.variants):
                if len(e.variants) > 1:
                    b.append('<h2>Definition %d of %d</h2>' % (i + 1, len(e.variants)))
                src = self.source_html(k, v.get('d'))
                cus = ', '.join(esc(c) for c in (v.get('cu') or []))
                meta = []
                if src:
                    meta.append('Defined at: %s' % src)
                if cus:
                    meta.append('Seen in %d compile unit%s, e.g. %s' % (v['n'], '' if v['n'] == 1 else 's', cus))
                if meta:
                    b.append('<p>' + '<br>\n'.join(meta) + '</p>')
                b.append('<pre>\n' + k.render_definition(e, v, prefix) + '\n</pre>')
                mt = k.render_methods(e, v, prefix)
                if mt:
                    b.append('<h3>Member functions</h3>')
                    b.append('<pre>\n' + mt + '\n</pre>')
        b.append('<h2>Other versions</h2>')
        b.append(self.versions_table(k, e))
        b.append('<h2>Used in</h2>')
        if e.used_in:
            users = sorted((k.entries[u] for u in e.used_in), key=lambda x: (x.name.lower(), x.kind))
            b.append('<ul>')
            for u in users:
                b.append('<li>%s <a href="../%s/%s.html">%s</a></li>' % (u.kind, u.dir, u.file, esc(u.name)))
            b.append('</ul>')
        else:
            b.append('<p>No other type in this kernel refers to it.</p>')
        crumbs = self.crumbs(k, '../') + [('<a href="../%s">%s</a>' % (KIND_INDEX[e.kind], KIND_TITLE[e.kind]), None),
                                           (esc(e.name), None)]
        self.emit('%s%s/%s.html' % (base, e.dir, e.file),
                  self.page('%s - %s' % (title, self.kernel_title(k)), '\n'.join(b), '../../../', crumbs))

    # functions / variables / symbols ------------------------------------------
    def _paged_listing(self, k, base, sub, title, items, namef, render_item, intro, anchor_prefix='a-'):
        pages = split_pages(items, namef)
        idx = ['<h1>%s</h1>' % esc(title),
               '<p>%s, %s: %d entries.</p>' % (esc(k.macos_label), esc(k.file), len(items)),
               '<p>%s</p>' % intro, '<table summary="Pages of this listing" border="1" cellpadding="3" cellspacing="0">',
               '<tr><th>Page</th><th>Entries</th><th>From</th><th>To</th></tr>']
        for key, group in pages:
            fname = key + '.html'
            idx.append('<tr><td><a href="%s">%s</a></td><td>%d</td><td>%s</td><td>%s</td></tr>'
                       % (fname, esc(key.upper()), len(group),
                          esc(namef(group[0])), esc(namef(group[-1]))))
        idx.append('</table>')
        self.emit(base + sub + '/index.html',
                  self.page('%s - %s' % (title, self.kernel_title(k)), '\n'.join(idx), '../../../',
                            self.crumbs(k, '../') + [(esc(title), None)]))
        nav = ' '.join('<a href="%s.html">%s</a>' % (key, esc(key)) for key, _g in pages)
        for key, group in pages:
            lines = []
            used = set()
            for it in group:
                # HTML 4 IDs must start with a letter
                anchor = anchor_prefix + re.sub(r'[^A-Za-z0-9_.]', '_', namef(it))
                a2 = anchor
                n = 2
                while a2 in used:
                    a2 = '%s.%d' % (anchor, n)
                    n += 1
                used.add(a2)
                lines.append(render_item(it, a2))
            b = ['<h1>%s: %s</h1>' % (esc(title), esc(key)),
                 '<p><a href="index.html">All pages</a>: ' + nav + '</p>',
                 '<pre>\n' + '\n'.join(lines) + '\n</pre>']
            self.emit('%s%s/%s.html' % (base, sub, key),
                      self.page('%s %s - %s' % (title, key, self.kernel_title(k)), '\n'.join(b), '../../../',
                                self.crumbs(k, '../') + [('<a href="index.html">%s</a>' % esc(title), None),
                                                         (esc(key), None)]))

    def write_functions(self, k, base):
        prefix = '../'

        def render(f, anchor):
            info = []
            if f.get('a') is not None:
                info.append(hx(f['a']))
                if f.get('s'):
                    info.append('(%s bytes)' % hx(f['s']))
            else:
                info.append('inline')
            src = self.source_html(k, f.get('d'))
            if src:
                info.append(src)
            return ('<a name="%s"></a>//%s\n%s\n' % (anchor, ' '.join(info), k.func_proto(f, prefix)))

        self._paged_listing(k, base, 'functions', 'Functions', k.data['functions'],
                            lambda f: f['n'], render,
                            'Every function with debug information: address (unslid) and size, source '
                            'location, prototype. <tt>//inline</tt> functions only exist inlined into '
                            'their callers.', 'f-')

    def write_variables(self, k, base):
        prefix = '../'

        def render(v, anchor):
            info = [hx(v['a']) if v.get('a') is not None else ('constant' if 'cv' in v else 'no address')]
            src = self.source_html(k, v.get('d'))
            if src:
                info.append(src)
            return '<a name="%s"></a>//%s\n%s\n' % (anchor, ' '.join(info), k.var_decl(v, prefix))

        self._paged_listing(k, base, 'variables', 'Global variables', k.data['variables'],
                            lambda v: v['n'], render,
                            'File-scope and global variables with debug information: address (unslid), '
                            'source location, declaration.', 'v-')

    def write_symbols(self, k, base):
        syms = k.data['symbols']

        def render(s, anchor):
            name, addr, typ, sect = s
            return '<a name="%s"></a>%016x %s %s%s' % (anchor, addr, typ, esc(name),
                                                        ('  ' + esc(sect)) if sect else '')

        def namef(s):
            n = s[0]
            return n[1:] if n.startswith('_') else n

        self._paged_listing(k, base, 'symbols', 'Symbols', syms, namef, render,
                            'The Mach-O symbol table (like <tt>nm</tt>): address, type, name, section. '
                            'Type letters: T text, D data, B bss, S other section, A absolute; '
                            'lower case means a local (non-exported) symbol. Pages are grouped by the '
                            'name without its leading underscore.', 's-')


def load_trees(data_dir):
    trees = {}
    tdir = os.path.join(data_dir, 'xnu-trees')
    if not os.path.isdir(tdir):
        return trees
    for fn in os.listdir(tdir):
        if not fn.endswith('.txt'):
            continue
        tag = fn[:-4]
        with open(os.path.join(tdir, fn)) as f:
            paths = [l.strip() for l in f if l.strip()]
        by_base = collections.defaultdict(list)
        for p in paths:
            by_base[p.rsplit('/', 1)[-1]].append(p)
        trees[tag] = {'set': set(paths), 'by_base': by_base}
    return trees


def clean_output(out):
    """Remove what a previous build generated, keep anything else (CNAME...)."""
    if not os.path.isdir(out):
        os.makedirs(out)
        return
    for fn in os.listdir(out):
        p = os.path.join(out, fn)
        if os.path.isdir(p) and re.match(r'^[0-9][0-9.]*_[0-9A-Za-z]+$', fn):
            shutil.rmtree(p)
        elif fn in ('index.html', 'about.html'):
            os.remove(p)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--config', default=os.path.join(ROOT, 'kernels.json'))
    ap.add_argument('--data', default=os.path.join(ROOT, 'data'))
    ap.add_argument('--out', default=os.path.join(ROOT, 'docs'))
    args = ap.parse_args()
    with open(args.config) as f:
        cfg = json.load(f)
    t0 = time.time()
    kernels = []
    for ent in cfg['kernels']:
        m = re.match(r'KDK_([0-9.]+)_([0-9A-Za-z]+)\.kdk$', ent['kdk'])
        path = os.path.join(args.data, '%s_%s' % (m.group(1), m.group(2)), ent['kernel'] + '.json.gz')
        if not os.path.exists(path):
            sys.stderr.write('missing %s (run tools/extract.py first) - skipped\n' % os.path.relpath(path, ROOT))
            continue
        with gzip.open(path, 'rb') as f:
            data = json.loads(f.read().decode('utf-8'))
        kernels.append(Kernel(data, cfg))
    if not kernels:
        raise SystemExit('no kernel data found')
    trees = load_trees(args.data)
    clean_output(args.out)
    nojekyll = os.path.join(args.out, '.nojekyll')
    if not os.path.exists(nojekyll):
        open(nojekyll, 'w').close()
    site = Site(cfg, kernels, args.out, trees)
    site.build()
    sys.stderr.write('wrote %d files to %s in %.1fs\n' % (site.files_written, os.path.relpath(args.out, ROOT),
                                                         time.time() - t0))


if __name__ == '__main__':
    main()
