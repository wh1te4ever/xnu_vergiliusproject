# -*- coding: utf-8 -*-
"""
Dependency-free Mach-O + DWARF (v2..v5) reader.

Only what is needed to pull type, function and variable information out of
Apple kernel dSYM bundles is implemented.  Works with the stock
/usr/bin/python3 that ships with macOS (3.9+); no pip packages required.
"""
import struct

_U16 = struct.Struct('<H').unpack_from
_U32 = struct.Struct('<I').unpack_from
_U64 = struct.Struct('<Q').unpack_from
_I8 = struct.Struct('<b').unpack_from

# --------------------------------------------------------------------------
# DWARF constants (only the ones we use)
# --------------------------------------------------------------------------
TAG_array_type = 0x01
TAG_class_type = 0x02
TAG_enumeration_type = 0x04
TAG_formal_parameter = 0x05
TAG_member = 0x0d
TAG_pointer_type = 0x0f
TAG_reference_type = 0x10
TAG_compile_unit = 0x11
TAG_structure_type = 0x13
TAG_subroutine_type = 0x15
TAG_typedef = 0x16
TAG_union_type = 0x17
TAG_unspecified_parameters = 0x18
TAG_inheritance = 0x1c
TAG_ptr_to_member_type = 0x1f
TAG_subrange_type = 0x21
TAG_base_type = 0x24
TAG_const_type = 0x26
TAG_enumerator = 0x28
TAG_subprogram = 0x2e
TAG_variable = 0x34
TAG_volatile_type = 0x35
TAG_restrict_type = 0x37
TAG_namespace = 0x39
TAG_unspecified_type = 0x3b
TAG_partial_unit = 0x3c
TAG_type_unit = 0x41
TAG_rvalue_reference_type = 0x42
TAG_atomic_type = 0x47
TAG_skeleton_unit = 0x4a
TAG_immutable_type = 0x4b
TAG_LLVM_ptrauth_type = 0x4300

AT_sibling = 0x01
AT_location = 0x02
AT_name = 0x03
AT_byte_size = 0x0b
AT_bit_offset = 0x0c
AT_bit_size = 0x0d
AT_stmt_list = 0x10
AT_low_pc = 0x11
AT_high_pc = 0x12
AT_language = 0x13
AT_comp_dir = 0x1b
AT_const_value = 0x1c
AT_containing_type = 0x1d
AT_inline = 0x20
AT_lower_bound = 0x22
AT_producer = 0x25
AT_prototyped = 0x27
AT_upper_bound = 0x2f
AT_abstract_origin = 0x31
AT_accessibility = 0x32
AT_artificial = 0x34
AT_count = 0x37
AT_data_member_location = 0x38
AT_decl_file = 0x3a
AT_decl_line = 0x3b
AT_declaration = 0x3c
AT_encoding = 0x3e
AT_external = 0x3f
AT_specification = 0x47
AT_type = 0x49
AT_virtuality = 0x4c
AT_vtable_elem_location = 0x4d
AT_ranges = 0x55
AT_explicit = 0x63
AT_object_pointer = 0x64
AT_data_bit_offset = 0x6b
AT_enum_class = 0x6d
AT_linkage_name = 0x6e
AT_str_offsets_base = 0x72
AT_addr_base = 0x73
AT_rnglists_base = 0x74
AT_noreturn = 0x87
AT_alignment = 0x88
AT_export_symbols = 0x89
AT_MIPS_linkage_name = 0x2007
AT_APPLE_flags = 0x3fe2
AT_APPLE_sdk = 0x3fef
# Pseudo attribute: DW_AT_high_pc encoded with an address form (absolute).
AT_high_pc_abs = 0x112

# Forms
FORM_addr = 0x01
FORM_block2 = 0x03
FORM_block4 = 0x04
FORM_data2 = 0x05
FORM_data4 = 0x06
FORM_data8 = 0x07
FORM_string = 0x08
FORM_block = 0x09
FORM_block1 = 0x0a
FORM_data1 = 0x0b
FORM_flag = 0x0c
FORM_sdata = 0x0d
FORM_strp = 0x0e
FORM_udata = 0x0f
FORM_ref_addr = 0x10
FORM_ref1 = 0x11
FORM_ref2 = 0x12
FORM_ref4 = 0x13
FORM_ref8 = 0x14
FORM_ref_udata = 0x15
FORM_indirect = 0x16
FORM_sec_offset = 0x17
FORM_exprloc = 0x18
FORM_flag_present = 0x19
FORM_strx = 0x1a
FORM_addrx = 0x1b
FORM_ref_sup4 = 0x1c
FORM_strp_sup = 0x1d
FORM_data16 = 0x1e
FORM_line_strp = 0x1f
FORM_ref_sig8 = 0x20
FORM_implicit_const = 0x21
FORM_loclistx = 0x22
FORM_rnglistx = 0x23
FORM_ref_sup8 = 0x24
FORM_strx1 = 0x25
FORM_strx2 = 0x26
FORM_strx3 = 0x27
FORM_strx4 = 0x28
FORM_addrx1 = 0x29
FORM_addrx2 = 0x2a
FORM_addrx3 = 0x2b
FORM_addrx4 = 0x2c
FORM_GNU_addr_index = 0x1f01
FORM_GNU_str_index = 0x1f02
FORM_GNU_ref_alt = 0x1f20
FORM_GNU_strp_alt = 0x1f21

_ADDR_FORMS = (FORM_addr, FORM_addrx, FORM_addrx1, FORM_addrx2, FORM_addrx3,
               FORM_addrx4, FORM_GNU_addr_index)

# Skip-program opcodes (negative numbers; non-negative = fixed byte count)
_SK_LEB = -1
_SK_STRING = -2
_SK_BLOCK = -3
_SK_BLOCK1 = -4
_SK_BLOCK2 = -5
_SK_BLOCK4 = -6
_SK_INDIRECT = -7


def uleb(data, pos):
    b = data[pos]
    pos += 1
    if b < 0x80:
        return b, pos
    result = b & 0x7f
    shift = 7
    while True:
        b = data[pos]
        pos += 1
        result |= (b & 0x7f) << shift
        if b < 0x80:
            return result, pos
        shift += 7


def sleb(data, pos):
    result = 0
    shift = 0
    while True:
        b = data[pos]
        pos += 1
        result |= (b & 0x7f) << shift
        shift += 7
        if b < 0x80:
            break
    if b & 0x40:
        result -= 1 << shift
    return result, pos


def _form_skip(form, offsize, addrsize, version):
    """Fixed size of a form (>=0) or a skip opcode (<0)."""
    if form in (FORM_data1, FORM_ref1, FORM_flag, FORM_strx1, FORM_addrx1):
        return 1
    if form in (FORM_data2, FORM_ref2, FORM_strx2, FORM_addrx2):
        return 2
    if form in (FORM_strx3, FORM_addrx3):
        return 3
    if form in (FORM_data4, FORM_ref4, FORM_ref_sup4, FORM_strx4, FORM_addrx4):
        return 4
    if form in (FORM_data8, FORM_ref8, FORM_ref_sig8, FORM_ref_sup8):
        return 8
    if form == FORM_data16:
        return 16
    if form in (FORM_flag_present, FORM_implicit_const):
        return 0
    if form == FORM_addr:
        return addrsize
    if form == FORM_ref_addr:
        return addrsize if version <= 2 else offsize
    if form in (FORM_strp, FORM_sec_offset, FORM_strp_sup, FORM_line_strp,
                FORM_GNU_ref_alt, FORM_GNU_strp_alt):
        return offsize
    if form in (FORM_sdata, FORM_udata, FORM_ref_udata, FORM_strx, FORM_addrx,
                FORM_loclistx, FORM_rnglistx, FORM_GNU_addr_index,
                FORM_GNU_str_index):
        return _SK_LEB
    if form == FORM_string:
        return _SK_STRING
    if form in (FORM_block, FORM_exprloc):
        return _SK_BLOCK
    if form == FORM_block1:
        return _SK_BLOCK1
    if form == FORM_block2:
        return _SK_BLOCK2
    if form == FORM_block4:
        return _SK_BLOCK4
    if form == FORM_indirect:
        return _SK_INDIRECT
    raise ValueError('unknown DWARF form 0x%x' % form)


class Abbrev(object):
    __slots__ = ('code', 'tag', 'children', 'specs', 'fixed', 'prog')

    def __init__(self, code, tag, children, specs, offsize, addrsize, version):
        self.code = code
        self.tag = tag
        self.children = children
        self.specs = specs
        prog = []
        for _at, form, _ic in specs:
            s = _form_skip(form, offsize, addrsize, version)
            if s >= 0 and prog and prog[-1] >= 0:
                prog[-1] += s
            else:
                prog.append(s)
        if not prog:
            self.fixed = 0
        elif len(prog) == 1 and prog[0] >= 0:
            self.fixed = prog[0]
        else:
            self.fixed = None
        self.prog = tuple(prog)


class Unit(object):
    __slots__ = ('index', 'start', 'end', 'die_start', 'version', 'offsize',
                 'addrsize', 'abbrev_off', 'unit_type', 'str_base',
                 'addr_base', 'rnglists_base', 'abbrevs', 'base_addr')

    def __init__(self, index, start, end, die_start, version, offsize,
                 addrsize, abbrev_off, unit_type):
        self.index = index
        self.start = start
        self.end = end
        self.die_start = die_start
        self.version = version
        self.offsize = offsize
        self.addrsize = addrsize
        self.abbrev_off = abbrev_off
        self.unit_type = unit_type
        self.str_base = None
        self.addr_base = None
        self.rnglists_base = None
        self.abbrevs = None
        self.base_addr = 0


class Node(object):
    """A materialised DIE."""
    __slots__ = ('off', 'tag', 'attrs', 'children', 'parent')

    def __init__(self, off, tag, attrs, parent):
        self.off = off
        self.tag = tag
        self.attrs = attrs
        self.children = []
        self.parent = parent

    def get(self, at, default=None):
        return self.attrs.get(at, default)

    def __repr__(self):
        return '<DIE 0x%x tag=0x%x %r>' % (self.off, self.tag,
                                          self.attrs.get(AT_name))


class _StrX(object):
    """Deferred DW_FORM_strx value (resolved once str_offsets_base is known)."""
    __slots__ = ('idx',)

    def __init__(self, idx):
        self.idx = idx


# --------------------------------------------------------------------------
# Mach-O
# --------------------------------------------------------------------------
CPU_TYPE_ARM64 = 0x0100000c
CPU_TYPE_X86_64 = 0x01000007


class MachO(object):
    def __init__(self, path, prefer_cpu=CPU_TYPE_ARM64):
        with open(path, 'rb') as f:
            data = f.read()
        self.path = path
        self.data = data
        base = 0
        magic = struct.unpack_from('>I', data, 0)[0]
        if magic in (0xcafebabe, 0xcafebabf):
            nfat = struct.unpack_from('>I', data, 4)[0]
            is64 = magic == 0xcafebabf
            p = 8
            slices = []
            for _ in range(nfat):
                if is64:
                    cpu, sub, off, size, align, _r = struct.unpack_from('>iiQQII', data, p)
                    p += 32
                else:
                    cpu, sub, off, size, align = struct.unpack_from('>iiIII', data, p)
                    p += 20
                slices.append((cpu, off))
            base = slices[0][1]
            for cpu, off in slices:
                if cpu == prefer_cpu:
                    base = off
                    break
        self.base = base
        magic = _U32(data, base)[0]
        if magic != 0xfeedfacf:
            raise ValueError('%s: not a 64-bit little-endian Mach-O' % path)
        (self.cputype, self.cpusubtype, self.filetype, ncmds, _sizeofcmds,
         self.flags, _res) = struct.unpack_from('<iiIIIII', data, base + 4)
        self.sections = {}
        self.section_list = []
        self.segments = []
        self.uuid = None
        self.symtab = None
        p = base + 32
        for _ in range(ncmds):
            cmd, cmdsize = struct.unpack_from('<II', data, p)
            if cmd == 0x19:  # LC_SEGMENT_64
                segname = data[p + 8:p + 24].split(b'\0', 1)[0].decode('ascii', 'replace')
                vmaddr, vmsize, fileoff, filesize, _maxp, _initp, nsects, _fl = \
                    struct.unpack_from('<QQQQiiII', data, p + 24)
                self.segments.append((segname, vmaddr, vmsize, fileoff, filesize))
                sp = p + 72
                for _j in range(nsects):
                    sectname = data[sp:sp + 16].split(b'\0', 1)[0].decode('ascii', 'replace')
                    sseg = data[sp + 16:sp + 32].split(b'\0', 1)[0].decode('ascii', 'replace')
                    addr, size, offset, _al, _ro, _nr, sflags, _r1, _r2, _r3 = \
                        struct.unpack_from('<QQIIIIIIII', data, sp + 32)
                    ent = (sseg, sectname, addr, size, offset, sflags)
                    self.section_list.append(ent)
                    self.sections[(sseg, sectname)] = ent
                    sp += 80
            elif cmd == 0x1b:  # LC_UUID
                u = data[p + 8:p + 24]
                h = u.hex().upper()
                self.uuid = '%s-%s-%s-%s-%s' % (h[0:8], h[8:12], h[12:16], h[16:20], h[20:32])
            elif cmd == 0x2:  # LC_SYMTAB
                self.symtab = struct.unpack_from('<IIII', data, p + 8)
            p += cmdsize

    def section_bytes(self, seg, sect):
        ent = self.sections.get((seg, sect))
        if ent is None or ent[3] == 0 or ent[4] == 0:
            return b''
        off = self.base + ent[4]
        return self.data[off:off + ent[3]]

    def symbols(self):
        """Yield (name, n_type, n_sect, n_desc, n_value) from LC_SYMTAB."""
        if not self.symtab:
            return
        symoff, nsyms, stroff, strsize = self.symtab
        data = self.data
        base = self.base
        strtab = data[base + stroff:base + stroff + strsize]
        p = base + symoff
        unpack = struct.Struct('<IBBHQ').unpack_from
        for _ in range(nsyms):
            strx, ntype, nsect, ndesc, nvalue = unpack(data, p)
            p += 16
            end = strtab.find(b'\0', strx)
            name = strtab[strx:end].decode('utf-8', 'replace')
            yield name, ntype, nsect, ndesc, nvalue


# --------------------------------------------------------------------------
# DWARF
# --------------------------------------------------------------------------
class Dwarf(object):
    def __init__(self, macho):
        sec = lambda n: macho.section_bytes('__DWARF', n)
        self.macho = macho
        self.info = sec('__debug_info')
        self.abbrev = sec('__debug_abbrev')
        self.str = sec('__debug_str')
        self.line = sec('__debug_line')
        self.str_offs = sec('__debug_str_offs')
        self.addr = sec('__debug_addr')
        self.line_str = sec('__debug_line_str')
        self.ranges = sec('__debug_ranges')
        self.rnglists = sec('__debug_rnglists')
        if not self.info:
            raise ValueError('%s: no __DWARF,__debug_info section' % macho.path)
        self._abbrev_raw = {}
        self._abbrev_compiled = {}
        self._strcache = {}
        self._linecache = {}
        self.units = self._scan_units()

    # -- strings -------------------------------------------------------------
    def strp(self, off, sect=None):
        cache = self._strcache
        if sect is None:
            s = cache.get(off)
            if s is not None:
                return s
            data = self.str
        else:
            data = sect
        end = data.find(b'\0', off)
        s = data[off:end].decode('utf-8', 'replace')
        if sect is None:
            cache[off] = s
        return s

    def strx(self, unit, idx):
        base = unit.str_base if unit.str_base is not None else (8 if unit.offsize == 4 else 16)
        if unit.offsize == 4:
            off = _U32(self.str_offs, base + idx * 4)[0]
        else:
            off = _U64(self.str_offs, base + idx * 8)[0]
        return self.strp(off)

    def addrx(self, unit, idx):
        base = unit.addr_base if unit.addr_base is not None else 8
        if unit.addrsize == 8:
            return _U64(self.addr, base + idx * 8)[0]
        return _U32(self.addr, base + idx * 4)[0]

    # -- units ---------------------------------------------------------------
    def _scan_units(self):
        units = []
        data = self.info
        n = len(data)
        pos = 0
        while pos + 11 <= n:
            start = pos
            length = _U32(data, pos)[0]
            pos += 4
            offsize = 4
            if length == 0xffffffff:
                length = _U64(data, pos)[0]
                pos += 8
                offsize = 8
            if length == 0:
                break
            end = pos + length
            version = _U16(data, pos)[0]
            pos += 2
            unit_type = 1
            if version >= 5:
                unit_type = data[pos]
                addrsize = data[pos + 1]
                pos += 2
                abbrev_off = _U32(data, pos)[0] if offsize == 4 else _U64(data, pos)[0]
                pos += offsize
                if unit_type in (4, 5):        # skeleton / split_compile
                    pos += 8
                elif unit_type in (2, 6):      # type / split_type
                    pos += 8 + offsize
            else:
                abbrev_off = _U32(data, pos)[0] if offsize == 4 else _U64(data, pos)[0]
                pos += offsize
                addrsize = data[pos]
                pos += 1
            units.append(Unit(len(units), start, end, pos, version, offsize,
                              addrsize, abbrev_off, unit_type))
            pos = end
        return units

    def _raw_abbrevs(self, off):
        tab = self._abbrev_raw.get(off)
        if tab is not None:
            return tab
        data = self.abbrev
        tab = {}
        pos = off
        while pos < len(data):
            code, pos = uleb(data, pos)
            if code == 0:
                break
            tag, pos = uleb(data, pos)
            children = data[pos] != 0
            pos += 1
            specs = []
            while True:
                at, pos = uleb(data, pos)
                form, pos = uleb(data, pos)
                ic = None
                if form == FORM_implicit_const:
                    ic, pos = sleb(data, pos)
                if at == 0 and form == 0:
                    break
                specs.append((at, form, ic))
            tab[code] = (tag, children, tuple(specs))
        self._abbrev_raw[off] = tab
        return tab

    def abbrevs_for(self, unit):
        if unit.abbrevs is not None:
            return unit.abbrevs
        key = (unit.abbrev_off, unit.version, unit.offsize, unit.addrsize)
        comp = self._abbrev_compiled.get(key)
        if comp is None:
            raw = self._raw_abbrevs(unit.abbrev_off)
            comp = {}
            for code, (tag, children, specs) in raw.items():
                comp[code] = Abbrev(code, tag, children, specs, unit.offsize,
                                    unit.addrsize, unit.version)
            self._abbrev_compiled[key] = comp
        unit.abbrevs = comp
        return comp

    # -- attribute decoding --------------------------------------------------
    def _skip(self, ab, data, pos, unit):
        if ab.fixed is not None:
            return pos + ab.fixed
        for s in ab.prog:
            if s >= 0:
                pos += s
            elif s == _SK_LEB:
                while data[pos] & 0x80:
                    pos += 1
                pos += 1
            elif s == _SK_STRING:
                pos = data.index(b'\0', pos) + 1
            elif s == _SK_BLOCK:
                n, pos = uleb(data, pos)
                pos += n
            elif s == _SK_BLOCK1:
                pos += 1 + data[pos]
            elif s == _SK_BLOCK2:
                pos += 2 + _U16(data, pos)[0]
            elif s == _SK_BLOCK4:
                pos += 4 + _U32(data, pos)[0]
            else:  # indirect
                form, pos = uleb(data, pos)
                _v, pos = self._read_form(form, None, data, pos, unit)
        return pos

    def _read_form(self, form, ic, data, pos, unit):
        """Decode one attribute value.  References are returned as absolute
        .debug_info offsets."""
        if form == FORM_ref4:
            return _U32(data, pos)[0] + unit.start, pos + 4
        if form == FORM_strp:
            if unit.offsize == 4:
                return self.strp(_U32(data, pos)[0]), pos + 4
            return self.strp(_U64(data, pos)[0]), pos + 8
        if form == FORM_data1 or form == FORM_flag:
            return data[pos], pos + 1
        if form == FORM_data2:
            return _U16(data, pos)[0], pos + 2
        if form == FORM_data4:
            return _U32(data, pos)[0], pos + 4
        if form == FORM_flag_present:
            return True, pos
        if form == FORM_ref_addr:
            if unit.version <= 2:
                if unit.addrsize == 8:
                    return _U64(data, pos)[0], pos + 8
                return _U32(data, pos)[0], pos + 4
            if unit.offsize == 4:
                return _U32(data, pos)[0], pos + 4
            return _U64(data, pos)[0], pos + 8
        if form == FORM_sec_offset or form == FORM_GNU_ref_alt or form == FORM_GNU_strp_alt \
                or form == FORM_strp_sup:
            if unit.offsize == 4:
                return _U32(data, pos)[0], pos + 4
            return _U64(data, pos)[0], pos + 8
        if form == FORM_addr:
            if unit.addrsize == 8:
                return _U64(data, pos)[0], pos + 8
            return _U32(data, pos)[0], pos + 4
        if form == FORM_exprloc or form == FORM_block:
            n, pos = uleb(data, pos)
            return data[pos:pos + n], pos + n
        if form == FORM_sdata:
            return sleb(data, pos)
        if form == FORM_udata:
            return uleb(data, pos)
        if form == FORM_data8:
            return _U64(data, pos)[0], pos + 8
        if form == FORM_ref1:
            return data[pos] + unit.start, pos + 1
        if form == FORM_ref2:
            return _U16(data, pos)[0] + unit.start, pos + 2
        if form == FORM_ref8:
            return _U64(data, pos)[0] + unit.start, pos + 8
        if form == FORM_ref_udata:
            v, pos = uleb(data, pos)
            return v + unit.start, pos
        if form == FORM_string:
            end = data.index(b'\0', pos)
            return data[pos:end].decode('utf-8', 'replace'), end + 1
        if form == FORM_implicit_const:
            return ic, pos
        if form == FORM_line_strp:
            off = _U32(data, pos)[0] if unit.offsize == 4 else _U64(data, pos)[0]
            return self.strp(off, self.line_str), pos + unit.offsize
        if form in (FORM_strx, FORM_GNU_str_index):
            idx, pos = uleb(data, pos)
            return self._strx_or_defer(unit, idx), pos
        if form == FORM_strx1:
            return self._strx_or_defer(unit, data[pos]), pos + 1
        if form == FORM_strx2:
            return self._strx_or_defer(unit, _U16(data, pos)[0]), pos + 2
        if form == FORM_strx3:
            v = data[pos] | (data[pos + 1] << 8) | (data[pos + 2] << 16)
            return self._strx_or_defer(unit, v), pos + 3
        if form == FORM_strx4:
            return self._strx_or_defer(unit, _U32(data, pos)[0]), pos + 4
        if form in (FORM_addrx, FORM_GNU_addr_index):
            idx, pos = uleb(data, pos)
            return self._addrx_or_defer(unit, idx), pos
        if form == FORM_addrx1:
            return self._addrx_or_defer(unit, data[pos]), pos + 1
        if form == FORM_addrx2:
            return self._addrx_or_defer(unit, _U16(data, pos)[0]), pos + 2
        if form == FORM_addrx3:
            v = data[pos] | (data[pos + 1] << 8) | (data[pos + 2] << 16)
            return self._addrx_or_defer(unit, v), pos + 3
        if form == FORM_addrx4:
            return self._addrx_or_defer(unit, _U32(data, pos)[0]), pos + 4
        if form == FORM_block1:
            n = data[pos]
            return data[pos + 1:pos + 1 + n], pos + 1 + n
        if form == FORM_block2:
            n = _U16(data, pos)[0]
            return data[pos + 2:pos + 2 + n], pos + 2 + n
        if form == FORM_block4:
            n = _U32(data, pos)[0]
            return data[pos + 4:pos + 4 + n], pos + 4 + n
        if form == FORM_data16:
            return data[pos:pos + 16], pos + 16
        if form in (FORM_loclistx, FORM_rnglistx):
            v, pos = uleb(data, pos)
            return ('x', v), pos
        if form == FORM_ref_sig8:
            return ('sig8', _U64(data, pos)[0]), pos + 8
        if form == FORM_ref_sup4:
            return None, pos + 4
        if form == FORM_ref_sup8:
            return None, pos + 8
        if form == FORM_indirect:
            f2, pos = uleb(data, pos)
            return self._read_form(f2, None, data, pos, unit)
        raise ValueError('unknown DWARF form 0x%x' % form)

    def _strx_or_defer(self, unit, idx):
        if unit.str_base is None and unit.version >= 5:
            return _StrX(idx)
        return self.strx(unit, idx)

    def _addrx_or_defer(self, unit, idx):
        if unit.addr_base is None and unit.version >= 5:
            return ('addrx', idx)
        return self.addrx(unit, idx)

    def _read_attrs(self, ab, data, pos, unit):
        attrs = {}
        rf = self._read_form
        for at, form, ic in ab.specs:
            v, pos = rf(form, ic, data, pos, unit)
            if at == AT_high_pc and form in _ADDR_FORMS:
                at = AT_high_pc_abs
            attrs[at] = v
        return attrs, pos

    # -- DIE tree ------------------------------------------------------------
    def parse_unit(self, unit, allow):
        """Parse a unit, materialising only DIEs for which
        ``allow[parent_tag]`` contains the DIE's tag.  The unit DIE itself is
        always materialised.  Returns (root_node, {offset: node})."""
        abbrevs = self.abbrevs_for(unit)
        data = self.info
        pos = unit.die_start
        end = unit.end
        nodes = {}
        stack = []
        skip = 0
        root = None
        skipf = self._skip
        readf = self._read_attrs
        empty = frozenset()
        while pos < end:
            off = pos
            b = data[pos]
            if b < 0x80:
                code = b
                pos += 1
            else:
                code, pos = uleb(data, pos)
            if code == 0:
                if skip:
                    skip -= 1
                elif stack:
                    stack.pop()
                continue
            ab = abbrevs[code]
            if skip:
                pos = skipf(ab, data, pos, unit)
                if ab.children:
                    skip += 1
                continue
            if stack:
                parent = stack[-1]
                if ab.tag not in allow.get(parent.tag, empty):
                    pos = skipf(ab, data, pos, unit)
                    if ab.children:
                        skip = 1
                    continue
            else:
                parent = None
                if root is not None:
                    # Unexpected sibling of the unit DIE (padding garbage).
                    break
            attrs, pos = readf(ab, data, pos, unit)
            node = Node(off, ab.tag, attrs, parent)
            nodes[off] = node
            if parent is None:
                root = node
                self._init_unit_bases(unit, node)
            else:
                parent.children.append(node)
            if ab.children:
                stack.append(node)
        return root, nodes

    def _init_unit_bases(self, unit, root):
        a = root.attrs
        if AT_str_offsets_base in a:
            unit.str_base = a[AT_str_offsets_base]
        if AT_addr_base in a:
            unit.addr_base = a[AT_addr_base]
        if AT_rnglists_base in a:
            unit.rnglists_base = a[AT_rnglists_base]
        for k, v in list(a.items()):
            if isinstance(v, _StrX):
                a[k] = self.strx(unit, v.idx)
            elif isinstance(v, tuple) and len(v) == 2 and v[0] == 'addrx':
                a[k] = self.addrx(unit, v[1])
        lo = a.get(AT_low_pc)
        if isinstance(lo, int):
            unit.base_addr = lo

    # -- ranges --------------------------------------------------------------
    def range_list(self, unit, value):
        """Return [(lo, hi), ...] for a DW_AT_ranges value."""
        out = []
        if unit.version < 5:
            if not isinstance(value, int):
                return out
            data = self.ranges
            pos = value
            base = unit.base_addr
            while pos + 16 <= len(data):
                lo, hi = struct.unpack_from('<QQ', data, pos)
                pos += 16
                if lo == 0 and hi == 0:
                    break
                if lo == 0xffffffffffffffff:
                    base = hi
                    continue
                out.append((base + lo, base + hi))
            return out
        data = self.rnglists
        if isinstance(value, tuple) and value[0] == 'x':
            rb = unit.rnglists_base or 0
            if unit.offsize == 4:
                pos = rb + _U32(data, rb + value[1] * 4)[0]
            else:
                pos = rb + _U64(data, rb + value[1] * 8)[0]
        elif isinstance(value, int):
            pos = value
        else:
            return out
        base = unit.base_addr
        while pos < len(data):
            kind = data[pos]
            pos += 1
            if kind == 0:      # end_of_list
                break
            elif kind == 1:    # base_addressx
                i, pos = uleb(data, pos)
                base = self.addrx(unit, i)
            elif kind == 2:    # startx_endx
                a, pos = uleb(data, pos)
                b, pos = uleb(data, pos)
                out.append((self.addrx(unit, a), self.addrx(unit, b)))
            elif kind == 3:    # startx_length
                a, pos = uleb(data, pos)
                n, pos = uleb(data, pos)
                s = self.addrx(unit, a)
                out.append((s, s + n))
            elif kind == 4:    # offset_pair
                a, pos = uleb(data, pos)
                b, pos = uleb(data, pos)
                out.append((base + a, base + b))
            elif kind == 5:    # base_address
                base = _U64(data, pos)[0]
                pos += 8
            elif kind == 6:    # start_end
                a, b = struct.unpack_from('<QQ', data, pos)
                pos += 16
                out.append((a, b))
            elif kind == 7:    # start_length
                a = _U64(data, pos)[0]
                pos += 8
                n, pos = uleb(data, pos)
                out.append((a, a + n))
            else:
                break
        return out

    # -- line table file names -----------------------------------------------
    def file_names(self, unit, root):
        """Return list of full file paths indexed by DW_AT_decl_file value."""
        stmt = root.attrs.get(AT_stmt_list)
        if not isinstance(stmt, int) or not self.line:
            return []
        comp_dir = root.attrs.get(AT_comp_dir) or ''
        key = (stmt, comp_dir)
        cached = self._linecache.get(key)
        if cached is not None:
            return cached
        data = self.line
        pos = stmt
        length = _U32(data, pos)[0]
        pos += 4
        offsize = 4
        if length == 0xffffffff:
            length = _U64(data, pos)[0]
            pos += 8
            offsize = 8
        version = _U16(data, pos)[0]
        pos += 2
        if version >= 5:
            pos += 2  # address_size, segment_selector_size
        pos += offsize  # header_length
        pos += 1  # minimum_instruction_length
        if version >= 4:
            pos += 1  # maximum_operations_per_instruction
        pos += 3  # default_is_stmt, line_base, line_range
        opcode_base = data[pos]
        pos += 1
        pos += opcode_base - 1
        files = []
        if version < 5:
            dirs = [comp_dir]
            while data[pos] != 0:
                end = data.index(b'\0', pos)
                dirs.append(data[pos:end].decode('utf-8', 'replace'))
                pos = end + 1
            pos += 1
            files.append(None)  # index 0 is invalid before DWARF 5
            while data[pos] != 0:
                end = data.index(b'\0', pos)
                name = data[pos:end].decode('utf-8', 'replace')
                pos = end + 1
                d, pos = uleb(data, pos)
                _t, pos = uleb(data, pos)
                _l, pos = uleb(data, pos)
                files.append(_join_path(comp_dir, dirs[d] if d < len(dirs) else '', name))
        else:
            fake = _LineUnit(offsize)

            def read_entries(pos):
                nfmt = data[pos]
                pos += 1
                fmts = []
                for _ in range(nfmt):
                    ct, pos = uleb(data, pos)
                    fm, pos = uleb(data, pos)
                    fmts.append((ct, fm))
                count, pos = uleb(data, pos)
                ents = []
                for _ in range(count):
                    ent = {}
                    for ct, fm in fmts:
                        if fm == FORM_line_strp:
                            off = _U32(data, pos)[0] if offsize == 4 else _U64(data, pos)[0]
                            v = self.strp(off, self.line_str)
                            pos += offsize
                        elif fm == FORM_strp:
                            off = _U32(data, pos)[0] if offsize == 4 else _U64(data, pos)[0]
                            v = self.strp(off)
                            pos += offsize
                        elif fm == FORM_string:
                            end = data.index(b'\0', pos)
                            v = data[pos:end].decode('utf-8', 'replace')
                            pos = end + 1
                        elif fm in (FORM_strx, FORM_strx1, FORM_strx2, FORM_strx3, FORM_strx4):
                            v, pos = self._read_form(fm, None, data, pos, unit)
                            if isinstance(v, _StrX):
                                v = self.strx(unit, v.idx)
                        else:
                            v, pos = self._read_form(fm, None, data, pos, fake)
                        ent[ct] = v
                    ents.append(ent)
                return ents, pos

            dir_ents, pos = read_entries(pos)
            file_ents, pos = read_entries(pos)
            dirs = [e.get(1, '') for e in dir_ents]
            for e in file_ents:
                d = e.get(2, 0)
                files.append(_join_path(comp_dir, dirs[d] if d < len(dirs) else '', e.get(1, '')))
        self._linecache[key] = files
        return files


class _LineUnit(object):
    """Minimal stand-in for a Unit when decoding line-table forms."""

    def __init__(self, offsize):
        self.offsize = offsize
        self.addrsize = 8
        self.version = 5
        self.start = 0
        self.str_base = None
        self.addr_base = None


def _join_path(comp_dir, d, name):
    if name.startswith('/'):
        return name
    if d and not d.startswith('/'):
        d = comp_dir.rstrip('/') + '/' + d if comp_dir else d
    if not d:
        d = comp_dir
    if not d:
        return name
    return d.rstrip('/') + '/' + name
