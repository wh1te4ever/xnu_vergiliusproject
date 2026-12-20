#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Extract every type (struct / class / union / enum / typedef), function,
global variable and Mach-O symbol from an XNU kernel in a Kernel Debug Kit
(KDK) and write them as gzip'ed JSON for build_site.py.

  python3 tools/extract.py                 # every kernel listed in kernels.json
  python3 tools/extract.py -j 2            # ... two at a time
  python3 tools/extract.py --kdk-root /path/to/extracted   # also look for KDK_*.kdk there
  python3 tools/extract.py --kernel /Library/Developer/KDKs/KDK_13.0_22A380.kdk/System/Library/Kernels/kernel.release.t8103

Only the Python 3 standard library is used.
"""
from __future__ import print_function

import argparse
import bisect
import collections
import gzip
import hashlib
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machodwarf as M  # noqa: E402

FORMAT_VERSION = 1
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

VOID = ('v',)
UNKNOWN = ('?',)

RECORD_TAGS = (M.TAG_structure_type, M.TAG_class_type, M.TAG_union_type)
# struct and class name the same entity in C++ (and C code often forward
# declares C++ classes as structs), so references use one kind for both.
REF_KIND = {
    M.TAG_structure_type: 'struct',
    M.TAG_class_type: 'struct',
    M.TAG_union_type: 'union',
    M.TAG_enumeration_type: 'enum',
}
# C spells the boolean type _Bool, C++ spells it bool; XNU sources use bool.
BASE_NAME_ALIASES = {'_Bool': 'bool'}
KIND_OF_TAG = {
    M.TAG_structure_type: 'struct',
    M.TAG_class_type: 'class',
    M.TAG_union_type: 'union',
    M.TAG_enumeration_type: 'enum',
    M.TAG_typedef: 'typedef',
}
TYPE_TAGS = frozenset([
    M.TAG_structure_type, M.TAG_class_type, M.TAG_union_type,
    M.TAG_enumeration_type, M.TAG_typedef, M.TAG_pointer_type,
    M.TAG_reference_type, M.TAG_rvalue_reference_type,
    M.TAG_ptr_to_member_type, M.TAG_const_type, M.TAG_volatile_type,
    M.TAG_restrict_type, M.TAG_atomic_type, M.TAG_immutable_type,
    M.TAG_LLVM_ptrauth_type, M.TAG_array_type, M.TAG_subroutine_type,
    M.TAG_base_type, M.TAG_unspecified_type,
])
_SCOPE_CHILDREN = TYPE_TAGS | frozenset([M.TAG_subprogram, M.TAG_variable, M.TAG_namespace])
_RECORD_CHILDREN = TYPE_TAGS | frozenset([M.TAG_member, M.TAG_inheritance,
                                          M.TAG_subprogram, M.TAG_variable])
_PARAMS = frozenset([M.TAG_formal_parameter, M.TAG_unspecified_parameters])
# parent tag -> tags of children that are materialised
ALLOW = {
    M.TAG_compile_unit: _SCOPE_CHILDREN,
    M.TAG_partial_unit: _SCOPE_CHILDREN,
    M.TAG_namespace: _SCOPE_CHILDREN,
    M.TAG_structure_type: _RECORD_CHILDREN,
    M.TAG_class_type: _RECORD_CHILDREN,
    M.TAG_union_type: _RECORD_CHILDREN,
    M.TAG_enumeration_type: frozenset([M.TAG_enumerator]),
    M.TAG_array_type: frozenset([M.TAG_subrange_type]),
    M.TAG_subroutine_type: _PARAMS,
    M.TAG_subprogram: _PARAMS,
}
CPP_LANGS = frozenset([0x04, 0x11, 0x19, 0x1a, 0x21, 0x2a, 0x2b])

AT_ptrauth_key = 0x3e04
AT_ptrauth_addr_disc = 0x3e05
AT_ptrauth_extra_disc = 0x3e06
AT_ptrauth_isa_pointer = 0x3e08
AT_ptrauth_auth_null = 0x3e09
AT_ptrauth_auth_mode = 0x3e0a
AT_GNU_vector = 0x2107

_BUILDROOT_RE = re.compile(r'^/System/Volumes/Data/SWE/[^/]+/BuildRoots/[^/]+/')
_XNU_SRC_RE = re.compile(r'/xnu-[0-9][^/]*/')


def norm_path(p):
    """Turn an absolute build path into something short and meaningful.

    xnu source tree    -> 'osfmk/kern/task.c'
    exported headers   -> 'EXPORT_HDRS/bsd/sys/proc.h'
    SDK headers        -> 'SDK/usr/local/include/...'
    generated objects  -> 'BUILD/RELEASE_ARM64_T8101/osfmk/...'
    """
    if not p:
        return None
    m = None
    for m in _XNU_SRC_RE.finditer(p):
        pass
    if m is not None:
        return p[m.end():]
    i = p.find('/EXPORT_HDRS/')
    if i >= 0:
        return 'EXPORT_HDRS/' + p[i + len('/EXPORT_HDRS/'):]
    i = p.find('.sdk/')
    if i >= 0:
        return 'SDK/' + p[i + len('.sdk/'):]
    i = p.find('/Objects/')
    if i >= 0:
        return 'BUILD/' + p[i + len('/Objects/'):]
    i = p.find('/Sources/xnu/')
    if i >= 0:
        return p[i + len('/Sources/xnu/'):]
    # other Apple projects built into the kernel (e.g. libdispatch's firehose):
    # .../Sources/<project>/<project>-<version>/src/... -> <project>-<version>/src/...
    i = p.find('/Sources/')
    if i >= 0:
        rest = p[i + len('/Sources/'):].split('/', 1)
        if len(rest) == 2:
            return rest[1]
    return _BUILDROOT_RE.sub('', p)


def parse_uconst_expr(loc):
    """DW_AT_data_member_location given as an expression (DWARF 2 style)."""
    if isinstance(loc, int):
        return loc
    if isinstance(loc, (bytes, bytearray)) and loc:
        op = loc[0]
        if op == 0x23:  # DW_OP_plus_uconst
            return M.uleb(loc, 1)[0]
        if op == 0x10:  # DW_OP_constu
            return M.uleb(loc, 1)[0]
    return 0


def vtable_index(loc):
    if isinstance(loc, (bytes, bytearray)) and loc and loc[0] == 0x10:  # DW_OP_constu
        return M.uleb(loc, 1)[0]
    if isinstance(loc, int):
        return loc
    return None


class CUCtx(object):
    __slots__ = ('unit', 'root', 'nodes', 'memo', 'files', 'cpp', 'name')

    def __init__(self, unit, root, nodes, files, cpp, name):
        self.unit = unit
        self.root = root
        self.nodes = nodes
        self.memo = {}
        self.files = files
        self.cpp = cpp
        self.name = name


class Extractor(object):
    def __init__(self, dwarf, verbose=False):
        self.dw = dwarf
        self.verbose = verbose
        self.unit_starts = [u.start for u in dwarf.units]
        self.cache = collections.OrderedDict()
        self.pinned = {}
        self.loads = collections.Counter()
        self.cur = None
        self.gmemo = {}
        self.types = {}      # (kind, qname) -> entry dict
        self.funcs = {}
        self.vars = {}
        self.base = {}
        self.stats = collections.Counter()

    # -- unit contexts --------------------------------------------------------
    # Units that are referenced from other units again and again (dsymutil
    # puts each ODR-uniqued C++ type in the first unit that defines it) are
    # pinned in memory instead of being re-parsed.
    PIN_AFTER = 2
    MAX_PINNED = 400
    LRU_SIZE = 8

    def load_ctx(self, idx):
        ctx = self.pinned.get(idx)
        if ctx is not None:
            return ctx
        ctx = self.cache.get(idx)
        if ctx is not None:
            self.cache.move_to_end(idx)
            return ctx
        u = self.dw.units[idx]
        root, nodes = self.dw.parse_unit(u, ALLOW)
        if root is None:
            return None
        files = [norm_path(f) for f in self.dw.file_names(u, root)]
        ctx = CUCtx(u, root, nodes, files,
                    root.attrs.get(M.AT_language) in CPP_LANGS,
                    norm_path(root.attrs.get(M.AT_name) or '?'))
        self.loads[idx] += 1
        if self.loads[idx] >= self.PIN_AFTER and len(self.pinned) < self.MAX_PINNED:
            self.pinned[idx] = ctx
            return ctx
        self.cache[idx] = ctx
        while len(self.cache) > self.LRU_SIZE:
            self.cache.popitem(last=False)
        return ctx

    def ctx_for(self, off):
        cur = self.cur
        if cur is not None and cur.unit.start <= off < cur.unit.end:
            return cur
        i = bisect.bisect_right(self.unit_starts, off) - 1
        if i < 0:
            return None
        if cur is not None and i != cur.unit.index:
            self.stats['cross_unit_lookups'] += 1
        return self.load_ctx(i)

    def node_at(self, off):
        if not isinstance(off, int):
            return None, None
        ctx = self.ctx_for(off)
        if ctx is None:
            return None, None
        return ctx.nodes.get(off), ctx

    # -- names ----------------------------------------------------------------
    def qname(self, ctx, node):
        name = node.attrs.get(M.AT_name) or '(anonymous)'
        parts = [name]
        p = node.parent
        while p is not None and p.tag not in (M.TAG_compile_unit, M.TAG_partial_unit):
            if p.tag == M.TAG_namespace:
                parts.append(p.attrs.get(M.AT_name) or '(anonymous namespace)')
            elif p.tag in RECORD_TAGS or p.tag == M.TAG_enumeration_type:
                if ctx.cpp:
                    parts.append(p.attrs.get(M.AT_name) or '(anonymous)')
            p = p.parent
        if len(parts) == 1:
            return name
        return '::'.join(reversed(parts))

    def decl(self, ctx, node):
        a = node.attrs
        f = a.get(M.AT_decl_file)
        if not isinstance(f, int) or f >= len(ctx.files) or ctx.files[f] is None:
            return None
        return (ctx.files[f], a.get(M.AT_decl_line) or 0)

    # -- type references ------------------------------------------------------
    def tref(self, off):
        if off is None:
            return VOID
        if not isinstance(off, int):
            return UNKNOWN
        r = self.gmemo.get(off)
        if r is not None:
            return r
        ctx = self.ctx_for(off)
        if ctx is None:
            return UNKNOWN
        r = ctx.memo.get(off)
        if r is not None:
            return r
        node = ctx.nodes.get(off)
        if node is None:
            self.stats['missing_type_die'] += 1
            return UNKNOWN
        ctx.memo[off] = UNKNOWN  # recursion guard
        r = self._make_tref(ctx, node)
        ctx.memo[off] = r
        return r

    def _make_tref(self, ctx, node):
        tag = node.tag
        a = node.attrs
        if tag in RECORD_TAGS or tag == M.TAG_enumeration_type:
            kind = REF_KIND[tag]
            if a.get(M.AT_name):
                r = ('n', kind, self.qname(ctx, node))
                self.gmemo[node.off] = r
                return r
            if a.get(M.AT_declaration):
                return ('s', kind, None)
            if tag == M.TAG_enumeration_type:
                return ('s', kind, self.enum_body(node))
            return ('s', kind, self.record_body(ctx, node))
        if tag == M.TAG_typedef:
            r = ('n', 'typedef', self.qname(ctx, node))
            self.gmemo[node.off] = r
            return r
        if tag == M.TAG_base_type:
            name = a.get(M.AT_name) or '?'
            name = BASE_NAME_ALIASES.get(name, name)
            if name not in self.base:
                self.base[name] = (a.get(M.AT_byte_size), a.get(M.AT_encoding))
            r = ('b', name)
            self.gmemo[node.off] = r
            return r
        if tag == M.TAG_unspecified_type:
            return ('b', a.get(M.AT_name) or 'void')
        t = a.get(M.AT_type)
        if tag == M.TAG_pointer_type:
            return ('p', self.tref(t))
        if tag == M.TAG_const_type or tag == M.TAG_immutable_type:
            return ('c', self.tref(t))
        if tag == M.TAG_LLVM_ptrauth_type:
            flags = []
            if a.get(AT_ptrauth_isa_pointer):
                flags.append('isa-pointer')
            if a.get(AT_ptrauth_auth_null):
                flags.append('authenticates-null-values')
            if AT_ptrauth_auth_mode in a:
                flags.append('mode=%s' % a[AT_ptrauth_auth_mode])
            return ('pa', a.get(AT_ptrauth_key, 0), 1 if a.get(AT_ptrauth_addr_disc) else 0,
                    a.get(AT_ptrauth_extra_disc, 0), tuple(flags), self.tref(t))
        if tag == M.TAG_volatile_type:
            return ('vo', self.tref(t))
        if tag == M.TAG_array_type:
            dims = []
            for ch in node.children:
                if ch.tag != M.TAG_subrange_type:
                    continue
                ca = ch.attrs
                n = -1
                cnt = ca.get(M.AT_count)
                if isinstance(cnt, int) and not isinstance(cnt, bool):
                    n = cnt if cnt >= 0 else -1
                else:
                    ub = ca.get(M.AT_upper_bound)
                    if isinstance(ub, int) and not isinstance(ub, bool):
                        lb = ca.get(M.AT_lower_bound, 0)
                        if not isinstance(lb, int):
                            lb = 0
                        n = ub - lb + 1 if ub >= lb else -1
                dims.append(n)
            if not dims:
                dims.append(-1)
            return ('a', self.tref(t), tuple(dims), 1 if a.get(AT_GNU_vector) else 0)
        if tag == M.TAG_subroutine_type:
            params = []
            va = 0
            for ch in node.children:
                if ch.tag == M.TAG_formal_parameter:
                    params.append(self.tref(ch.attrs.get(M.AT_type)))
                elif ch.tag == M.TAG_unspecified_parameters:
                    va = 1
            proto = 1 if (a.get(M.AT_prototyped) or ctx.cpp) else 0
            return ('f', self.tref(t), tuple(params), va, proto)
        if tag == M.TAG_reference_type:
            return ('r', self.tref(t))
        if tag == M.TAG_rvalue_reference_type:
            return ('rr', self.tref(t))
        if tag == M.TAG_restrict_type:
            return ('re', self.tref(t))
        if tag == M.TAG_atomic_type:
            return ('at', self.tref(t))
        if tag == M.TAG_ptr_to_member_type:
            return ('m', self.tref(a.get(M.AT_containing_type)), self.tref(t))
        self.stats['unhandled_tag_0x%x' % tag] += 1
        return UNKNOWN

    # -- bodies ---------------------------------------------------------------
    def _base_size(self, t):
        if t[0] == 'b':
            info = self.base.get(t[1])
            if info and info[0]:
                return info[0]
        return None

    def record_body(self, ctx, node):
        a = node.attrs
        members = []
        bases = []
        statics = []
        for ch in node.children:
            t = ch.tag
            ca = ch.attrs
            if t == M.TAG_member:
                mt = self.tref(ca.get(M.AT_type))
                name = ca.get(M.AT_name)
                if (M.AT_data_member_location not in ca and M.AT_data_bit_offset not in ca
                        and (ca.get(M.AT_external) or ca.get(M.AT_declaration))):
                    statics.append((name, mt))
                    continue
                loc = parse_uconst_expr(ca.get(M.AT_data_member_location, 0))
                bsz = ca.get(M.AT_bit_size, 0) or 0
                if M.AT_data_bit_offset in ca:
                    boff = ca[M.AT_data_bit_offset]
                elif bsz and M.AT_bit_offset in ca:
                    storage = ca.get(M.AT_byte_size) or self._base_size(mt) or 4
                    boff = loc * 8 + storage * 8 - ca[M.AT_bit_offset] - bsz
                else:
                    boff = loc * 8
                members.append((name, mt, boff, bsz))
            elif t == M.TAG_inheritance:
                loc = parse_uconst_expr(ca.get(M.AT_data_member_location, 0))
                bases.append((self.tref(ca.get(M.AT_type)), loc,
                              ca.get(M.AT_virtuality, 0) or 0,
                              ca.get(M.AT_accessibility, 0) or 0))
            elif t == M.TAG_variable:
                statics.append((ca.get(M.AT_name), self.tref(ca.get(M.AT_type))))
        return (a.get(M.AT_byte_size), tuple(members), tuple(bases), tuple(statics))

    def enum_body(self, node):
        a = node.attrs
        vals = []
        for ch in node.children:
            if ch.tag == M.TAG_enumerator:
                v = ch.attrs.get(M.AT_const_value)
                if isinstance(v, (bytes, bytearray)):
                    v = int.from_bytes(v, 'little')
                vals.append((ch.attrs.get(M.AT_name), v))
        under = self.tref(a.get(M.AT_type)) if M.AT_type in a else None
        return (a.get(M.AT_byte_size), tuple(vals), under, 1 if a.get(M.AT_enum_class) else 0)

    def methods(self, node):
        out = []
        for ch in node.children:
            if ch.tag != M.TAG_subprogram:
                continue
            ca = ch.attrs
            name = ca.get(M.AT_name)
            if not name:
                continue
            params = []
            va = 0
            static = True
            const = False
            for p in ch.children:
                if p.tag == M.TAG_formal_parameter:
                    pt = self.tref(p.attrs.get(M.AT_type))
                    if p.attrs.get(M.AT_artificial):
                        static = False
                        if pt[0] == 'p' and pt[1][0] == 'c':
                            const = True
                        continue
                    params.append((p.attrs.get(M.AT_name), pt))
                elif p.tag == M.TAG_unspecified_parameters:
                    va = 1
            if M.AT_object_pointer in ca:
                static = False
            out.append({
                'n': name,
                'r': self.tref(ca.get(M.AT_type)),
                'p': params,
                'va': va,
                'virt': ca.get(M.AT_virtuality, 0) or 0,
                'vi': vtable_index(ca.get(M.AT_vtable_elem_location)),
                'st': 1 if static else 0,
                'c': 1 if const else 0,
                'art': 1 if ca.get(M.AT_artificial) else 0,
                'acc': ca.get(M.AT_accessibility, 0) or 0,
                'l': ca.get(M.AT_linkage_name) or ca.get(M.AT_MIPS_linkage_name),
            })
        return out

    # -- definitions ----------------------------------------------------------
    def add_type(self, ctx, node):
        a = node.attrs
        name = a.get(M.AT_name)
        if not name:
            return
        kind = KIND_OF_TAG[node.tag]
        q = self.qname(ctx, node)
        key = (REF_KIND.get(node.tag, kind), q)
        ent = self.types.get(key)
        if ent is None:
            ent = {'variants': {}, 'declared': False, 'kw': set(), 'decl_kw': kind}
            self.types[key] = ent
        if a.get(M.AT_declaration):
            ent['declared'] = True
            return
        ent['kw'].add(kind)
        if kind == 'typedef':
            body = self.tref(a.get(M.AT_type))
        elif kind == 'enum':
            body = self.enum_body(node)
        else:
            body = self.record_body(ctx, node)
        h = hashlib.sha1(repr((key[0], body)).encode('utf-8')).hexdigest()[:16]
        var = ent['variants'].get(h)
        if var is None:
            var = {'body': body, 'count': 0, 'decl': self.decl(ctx, node),
                   'cus': [], 'methods': collections.OrderedDict()}
            ent['variants'][h] = var
        var['count'] += 1
        if len(var['cus']) < 3 and ctx.name not in var['cus']:
            var['cus'].append(ctx.name)
        if node.tag in RECORD_TAGS:
            for m in self.methods(node):
                mk = (m['n'], m['l'], repr(m['p']))
                if mk not in var['methods']:
                    var['methods'][mk] = m

    def _chain(self, node, attrs=(M.AT_abstract_origin, M.AT_specification)):
        chain = [node]
        seen = set([node.off])
        n = node
        while True:
            nxt = None
            for at in attrs:
                v = n.attrs.get(at)
                if isinstance(v, int):
                    nxt = v
                    break
            if nxt is None or nxt in seen:
                break
            seen.add(nxt)
            n2, _c = self.node_at(nxt)
            if n2 is None:
                break
            chain.append(n2)
            n = n2
        return chain

    @staticmethod
    def _pick(chain, at):
        for n in chain:
            v = n.attrs.get(at)
            if v is not None:
                return v
        return None

    def _decl_of_chain(self, chain):
        for n in chain:
            if M.AT_decl_file in n.attrs:
                ctx = self.ctx_for(n.off)
                if ctx is not None:
                    d = self.decl(ctx, n)
                    if d:
                        return d
        return None

    def _qname_of_chain(self, chain):
        # The declaration (last element) carries the scope (class / namespace).
        for n in reversed(chain):
            if n.attrs.get(M.AT_name):
                ctx = self.ctx_for(n.off)
                return self.qname(ctx, n)
        return None

    def add_function(self, ctx, node):
        a = node.attrs
        if a.get(M.AT_declaration):
            return
        low = a.get(M.AT_low_pc)
        size = None
        if isinstance(low, int):
            hp = a.get(M.AT_high_pc)
            hpa = a.get(M.AT_high_pc_abs)
            if isinstance(hp, int) and not isinstance(hp, bool):
                size = hp
            elif isinstance(hpa, int):
                size = hpa - low
        elif M.AT_ranges in a:
            rl = self.dw.range_list(ctx.unit, a[M.AT_ranges])
            if rl:
                low = min(r[0] for r in rl)
                size = sum(r[1] - r[0] for r in rl)
                self.stats['func_with_ranges'] += 1
            else:
                low = None
        else:
            low = None
        chain = self._chain(node)
        qn = self._qname_of_chain(chain)
        if not qn:
            return
        linkage = self._pick(chain, M.AT_linkage_name) or self._pick(chain, M.AT_MIPS_linkage_name)
        ret = self.tref(self._pick(chain, M.AT_type))
        # parameters: prefer the concrete DIE's own list, else the origin's
        src = None
        for n in chain:
            if any(c.tag in _PARAMS for c in n.children):
                src = n
                break
        params = []
        va = 0
        method = 0
        const = 0
        if src is not None:
            for p in src.children:
                if p.tag == M.TAG_formal_parameter:
                    pch = self._chain(p, (M.AT_abstract_origin,))
                    pt = self.tref(self._pick(pch, M.AT_type))
                    if self._pick(pch, M.AT_artificial):
                        method = 1
                        if pt[0] == 'p' and pt[1][0] == 'c':
                            const = 1
                        continue
                    params.append((self._pick(pch, M.AT_name), pt))
                elif p.tag == M.TAG_unspecified_parameters:
                    va = 1
        rec = {
            'n': qn,
            'l': linkage,
            'a': low,
            's': size,
            'r': ret,
            'p': params,
            'va': va,
            'd': self._decl_of_chain(chain),
            'x': 1 if self._pick(chain, M.AT_external) else 0,
            'i': 1 if low is None else 0,
        }
        if not (self._pick(chain, M.AT_prototyped) or ctx.cpp):
            rec['kr'] = 1   # unprototyped (K&R) C function
        if method:
            rec['m'] = 1
            if const:
                rec['c'] = 1
        if self._pick(chain, M.AT_noreturn):
            rec['nr'] = 1
        if low is not None:
            key = (qn, low)
        else:
            key = (qn, None, repr((ret, params, va)))
        old = self.funcs.get(key)
        if old is None:
            self.funcs[key] = rec

    def _addr_of_loc(self, unit, loc):
        if not isinstance(loc, (bytes, bytearray)) or not loc:
            return None
        op = loc[0]
        if op == 0x03 and len(loc) >= 1 + unit.addrsize:  # DW_OP_addr
            if unit.addrsize == 8:
                return int.from_bytes(loc[1:9], 'little')
            return int.from_bytes(loc[1:5], 'little')
        if op in (0xa1, 0xfb):  # DW_OP_addrx / DW_OP_GNU_addr_index
            idx = M.uleb(loc, 1)[0]
            try:
                return self.dw.addrx(unit, idx)
            except Exception:
                return None
        return None

    def add_variable(self, ctx, node):
        a = node.attrs
        addr = self._addr_of_loc(ctx.unit, a.get(M.AT_location))
        if a.get(M.AT_declaration) and addr is None:
            return
        chain = self._chain(node, (M.AT_specification, M.AT_abstract_origin))
        qn = self._qname_of_chain(chain)
        if not qn:
            return
        t = self.tref(self._pick(chain, M.AT_type))
        rec = {
            'n': qn,
            'l': self._pick(chain, M.AT_linkage_name) or self._pick(chain, M.AT_MIPS_linkage_name),
            'a': addr,
            't': t,
            'd': self._decl_of_chain(chain),
            'x': 1 if self._pick(chain, M.AT_external) else 0,
        }
        cv = a.get(M.AT_const_value)
        if isinstance(cv, int) and not isinstance(cv, bool):
            rec['cv'] = cv
        if addr is not None:
            key = (qn, addr)
        else:
            key = (qn, None, repr(t), repr(rec['d']), rec.get('cv'))
        if key not in self.funcs and key not in self.vars:
            self.vars[key] = rec

    # -- driver ---------------------------------------------------------------
    def walk_scope(self, ctx, node):
        for ch in node.children:
            tag = ch.tag
            if tag in KIND_OF_TAG:
                self.add_type(ctx, ch)
                if tag in RECORD_TAGS:
                    # nested types (C++ scopes; C nested definitions too)
                    for g in ch.children:
                        if g.tag in KIND_OF_TAG:
                            self._nested(ctx, g)
            elif tag == M.TAG_subprogram:
                self.add_function(ctx, ch)
            elif tag == M.TAG_variable:
                self.add_variable(ctx, ch)
            elif tag == M.TAG_namespace:
                self.walk_scope(ctx, ch)

    def _nested(self, ctx, node):
        self.add_type(ctx, node)
        if node.tag in RECORD_TAGS:
            for g in node.children:
                if g.tag in KIND_OF_TAG:
                    self._nested(ctx, g)

    def run(self, progress=True):
        t0 = time.time()
        n = len(self.dw.units)
        for i in range(n):
            ctx = self.load_ctx(i)
            if ctx is None:
                continue
            self.cur = ctx
            self.walk_scope(ctx, ctx.root)
            if progress and (i % 100 == 0 or i == n - 1):
                sys.stderr.write('  [%d/%d units] %d types, %d functions, %d variables (%.1fs)\n'
                                 % (i + 1, n, len(self.types), len(self.funcs),
                                    len(self.vars), time.time() - t0))
        self.cur = None


# --------------------------------------------------------------------------
# JSON serialisation
# --------------------------------------------------------------------------
def jsonable(x):
    if isinstance(x, tuple) or isinstance(x, list):
        return [jsonable(i) for i in x]
    if isinstance(x, dict):
        return dict((k, jsonable(v)) for k, v in x.items())
    return x


def kernel_info(kernel_path, dsym_dwarf, macho_k, macho_d, dw, kdk_name, kernel_name):
    info = collections.OrderedDict()
    info['file'] = kernel_name
    m = re.match(r'KDK_([0-9.]+)_([0-9A-Za-z]+)\.kdk$', kdk_name or '')
    info['macos'] = m.group(1) if m else None
    info['build'] = m.group(2) if m else None
    info['kdk'] = kdk_name
    parts = kernel_name.split('.')
    info['variant'] = parts[1] if len(parts) > 1 else None   # release/development/kasan
    info['soc'] = parts[2] if len(parts) > 2 else None        # t8101, t6000, vmapple ...
    vs = None
    if macho_k is not None:
        data = macho_k.data
        i = data.find(b'Darwin Kernel Version ')
        if i >= 0:
            j = data.find(b'\0', i)
            vs = data[i:j].decode('ascii', 'replace')
        info['uuid'] = macho_k.uuid
        for seg in macho_k.segments:
            if seg[0] == '__TEXT':
                info['text_base'] = seg[1]
                break
    info['version_string'] = vs
    xm = re.search(r'root:(xnu[-_][0-9.]+)~[0-9]+/(\S+)', vs or '')
    info['xnu'] = xm.group(1) if xm else None
    info['config'] = xm.group(2) if xm else None
    info['dsym_uuid'] = macho_d.uuid
    info['dwarf_versions'] = sorted(set(u.version for u in dw.units))
    info['units'] = len(dw.units)
    # compiler / board configuration from the first compile unit
    root, _n = dw.parse_unit(dw.units[0], {})
    if root is not None:
        info['producer'] = root.attrs.get(M.AT_producer)
        info['sdk'] = root.attrs.get(M.AT_APPLE_sdk)
        flags = root.attrs.get(M.AT_APPLE_flags) or ''
        bm = re.findall(r'-D\s*(ARM64_BOARD_CONFIG_[A-Za-z0-9_]+)', flags)
        info['board_config'] = sorted(set(bm))
        cm = re.search(r'-mcpu=(\S+)', flags)
        info['mcpu'] = cm.group(1) if cm else None
        am = re.search(r'-arch\s+(\S+)', flags)
        info['arch'] = am.group(1) if am else None
    return info


def symbol_table(macho):
    """Defined symbols from LC_SYMTAB, like `nm`."""
    sects = [None] + [(s[0], s[1]) for s in macho.section_list]
    out = []
    for name, ntype, nsect, _ndesc, nvalue in macho.symbols():
        if ntype & 0xe0:      # N_STAB debugging entries
            continue
        t = ntype & 0x0e
        ext = ntype & 0x01
        if t == 0x0e:         # N_SECT
            seg, sect = sects[nsect] if nsect < len(sects) else ('?', '?')
            if sect in ('__text', '__hib_text', '__commpage_text') or seg.startswith('__TEXT_EXEC'):
                c = 'T'
            elif sect in ('__bss', '__common'):
                c = 'B'
            elif sect in ('__data', '__const') and not seg.startswith('__TEXT'):
                c = 'D'
            else:
                c = 'S'
            sname = '%s,%s' % (seg, sect)
        elif t == 0x02:       # N_ABS
            c = 'A'
            sname = None
        elif t == 0x0a:       # N_INDR
            c = 'I'
            sname = None
        else:
            continue
        if not ext:
            c = c.lower()
        out.append([name, nvalue, c, sname])
    out.sort(key=lambda r: (r[0], r[1]))
    return out


def extract_kernel(kernel_path, out_path, kdk_name=None, verbose=True):
    kernel_path = os.path.abspath(kernel_path)
    kernel_name = os.path.basename(kernel_path)
    if kdk_name is None:
        m = re.search(r'/(KDK_[^/]+\.kdk)/', kernel_path)
        kdk_name = m.group(1) if m else None
    dsym = os.path.join(kernel_path + '.dSYM', 'Contents', 'Resources', 'DWARF', kernel_name)
    if not os.path.exists(dsym):
        raise SystemExit('dSYM not found: %s' % dsym)
    t0 = time.time()
    sys.stderr.write('[%s] %s\n' % (kdk_name, kernel_name))
    macho_d = M.MachO(dsym)
    dw = M.Dwarf(macho_d)
    macho_k = M.MachO(kernel_path) if os.path.exists(kernel_path) else None
    info = kernel_info(kernel_path, dsym, macho_k, macho_d, dw, kdk_name, kernel_name)

    ex = Extractor(dw)
    ex.run(progress=verbose)

    types = []
    for (kind, name), ent in ex.types.items():
        if kind == 'struct':
            if 'class' in ent['kw'] or (not ent['kw'] and ent['decl_kw'] == 'class'):
                kind = 'class'
        variants = []
        for h, var in ent['variants'].items():
            v = collections.OrderedDict()
            v['h'] = h
            v['n'] = var['count']
            v['d'] = var['decl']
            v['cu'] = var['cus']
            v['b'] = var['body']
            if var['methods']:
                v['m'] = list(var['methods'].values())
            variants.append(v)
        variants.sort(key=lambda v: (-v['n'], v['h']))
        types.append([kind, name, variants])
    types.sort(key=lambda t: (t[1], t[0]))

    funcs = list(ex.funcs.values())
    # Drop abstract inline-only entries when a concrete copy with the same name exists.
    concrete = set(f['n'] for f in funcs if f['a'] is not None)
    funcs = [f for f in funcs if f['a'] is not None or f['n'] not in concrete]
    funcs.sort(key=lambda f: (f['n'], f['a'] if f['a'] is not None else -1))
    variables = list(ex.vars.values())
    variables.sort(key=lambda v: (v['n'], v['a'] if v['a'] is not None else -1))

    # The dSYM carries the full symbol table (locals included); the kernel
    # binary only keeps exported symbols.
    symbols = symbol_table(macho_d)
    if not symbols and macho_k is not None:
        symbols = symbol_table(macho_k)

    stats = dict(ex.stats)
    stats['seconds'] = round(time.time() - t0, 1)
    out = collections.OrderedDict()
    out['format'] = FORMAT_VERSION
    out['kernel'] = info
    out['stats'] = stats
    out['base_types'] = dict((k, list(v)) for k, v in sorted(ex.base.items()))
    out['types'] = jsonable(types)
    out['functions'] = jsonable(funcs)
    out['variables'] = jsonable(variables)
    out['symbols'] = symbols

    d = os.path.dirname(out_path)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    tmp = out_path + '.tmp'
    with gzip.GzipFile(tmp, 'wb', compresslevel=9, mtime=0) as f:
        f.write(json.dumps(out, separators=(',', ':'), sort_keys=False).encode('utf-8'))
    os.replace(tmp, out_path)
    sys.stderr.write('[%s] %s: %d types, %d functions, %d variables, %d symbols -> %s (%.1fs)\n'
                     % (kdk_name, kernel_name, len(types), len(funcs), len(variables),
                        len(symbols), os.path.relpath(out_path, ROOT), time.time() - t0))
    if ex.stats:
        sys.stderr.write('    stats: %s\n' % dict(ex.stats))
    return out_path


def data_path_for(kdk_name, kernel_name):
    m = re.match(r'KDK_([0-9.]+)_([0-9A-Za-z]+)\.kdk$', kdk_name)
    if not m:
        raise SystemExit('cannot parse KDK name: %s' % kdk_name)
    return os.path.join(ROOT, 'data', '%s_%s' % (m.group(1), m.group(2)), kernel_name + '.json.gz')


def find_kernel(roots, kdk_name, kernel_name):
    for root in roots:
        k = os.path.join(root, kdk_name, 'System', 'Library', 'Kernels', kernel_name)
        if os.path.exists(k):
            return k
    return None


def _job(args):
    kernel_path, out_path, kdk_name = args
    return extract_kernel(kernel_path, out_path, kdk_name)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--config', default=os.path.join(ROOT, 'kernels.json'))
    ap.add_argument('--kernel', action='append', help='path to a kernel inside a KDK (repeatable)')
    ap.add_argument('--kdk-root', action='append', default=[], metavar='DIR',
                    help='another folder holding KDK_*.kdk bundles, searched after the kdk_root of '
                         'kernels.json (repeatable)')
    ap.add_argument('--only', help='only kernels whose "KDK/kernel" contains this text')
    ap.add_argument('--force', action='store_true', help='re-extract even if the JSON exists')
    ap.add_argument('-j', '--jobs', type=int, default=2)
    args = ap.parse_args()

    jobs = []
    if args.kernel:
        for k in args.kernel:
            m = re.search(r'/(KDK_[^/]+\.kdk)/', os.path.abspath(k))
            if not m:
                raise SystemExit('kernel path must be inside a KDK_*.kdk bundle: %s' % k)
            jobs.append((k, data_path_for(m.group(1), os.path.basename(k)), m.group(1)))
    else:
        with open(args.config) as f:
            cfg = json.load(f)
        roots = [cfg.get('kdk_root', '/Library/Developer/KDKs')] + args.kdk_root
        for ent in cfg['kernels']:
            out = data_path_for(ent['kdk'], ent['kernel'])
            k = find_kernel(roots, ent['kdk'], ent['kernel'])
            if k is None:
                if os.path.exists(out):
                    sys.stderr.write('skip (KDK not found, keeping the existing data): %s\n'
                                     % os.path.relpath(out, ROOT))
                else:
                    sys.stderr.write('missing: %s/%s is in none of %s\n'
                                     % (ent['kdk'], ent['kernel'], ', '.join(roots)))
                continue
            jobs.append((k, out, ent['kdk']))
    if args.only:
        jobs = [j for j in jobs if args.only in '%s/%s' % (j[2], os.path.basename(j[0]))]
    if not args.force:
        todo = [j for j in jobs if not os.path.exists(j[1])]
        for j in jobs:
            if j not in todo:
                sys.stderr.write('skip (exists, use --force): %s\n' % os.path.relpath(j[1], ROOT))
        jobs = todo
    if not jobs:
        return
    if args.jobs > 1 and len(jobs) > 1:
        import multiprocessing
        with multiprocessing.Pool(min(args.jobs, len(jobs))) as pool:
            for _r in pool.imap_unordered(_job, jobs):
                pass
    else:
        for j in jobs:
            _job(j)


if __name__ == '__main__':
    main()
