# xnu_vergiliusproject

**English** | [한국어](README_ko.md)

A static website for looking up the structures, unions, enumerations, typedefs, C++ classes, functions,
global variables and symbols of the macOS kernel (XNU), **by macOS version and by chip (SoC)**.
Inspired by the [Vergilius Project](https://www.vergiliusproject.com/) for Windows kernels (not affiliated with it).

Site: https://wh1te4ever.github.io/xnu_vergiliusproject/

All data is extracted automatically from the DWARF debug information in the `.dSYM` bundles of Apple's
Kernel Debug Kits (KDKs). Nothing is written by hand, so names, sizes and offsets are exactly what the
compiler produced for that kernel.

## Included kernels

903 release kernels for Apple silicon (arm64e) from 136 builds of 124 macOS versions, macOS 11.0.1 to 27.3.
Development and KASAN builds and Intel (x86_64) kernels are not included.

| Kernel | Board configuration | SoC |
|---|---|---|
| `kernel.release.t8020` | T8020 (macOS 11), T8020_T8027_T8028 (macOS 12) | Apple A12Z (Developer Transition Kit) |
| `kernel.release.t8101` | T8101 (macOS 11), T8101_T8103 (macOS 12) | Apple M1 |
| `kernel.release.t8103` | T8103 | Apple M1 (the kernel's name from macOS 13) |
| `kernel.release.t6000` | T6000 | Apple M1 Pro / M1 Max / M1 Ultra |
| `kernel.release.t8110` | T8110_T8112 | Apple M2 (the kernel's name in macOS 12) |
| `kernel.release.t8112` | T8112 | Apple M2 (the kernel's name from macOS 13) |
| `kernel.release.t6020` | T6020 | Apple M2 Pro / M2 Max / M2 Ultra |
| `kernel.release.t8122` | T8122_T8130 | Apple M3 |
| `kernel.release.t6030` | T6030 | Apple M3 Pro |
| `kernel.release.t6031` | T6031 | Apple M3 Max / M3 Ultra |
| `kernel.release.t8132` | T8132 | Apple M4 |
| `kernel.release.t6041` | T6041 | Apple M4 Pro / M4 Max |
| `kernel.release.t8142` | T8142 | Apple M5 |
| `kernel.release.t6050` | T6050 | Apple M5 Pro / M5 Max |
| `kernel.release.t8140` | T8140 | Apple A18 Pro |
| `kernel.release.t8152` | T8152 | Apple M6 |
| `kernel.release.vmapple` | VMAPPLE | Apple virtual machine (Virtualization.framework) |

The macOS 11.0.1 to 11.2.3 KDKs contain only one Apple silicon kernel, for the DTK (t8020), and the 11.3 to
11.7.9 KDKs only one, for the M1 (t8101). The macOS 12 KDKs contain t8101, t6000, t8020 and vmapple, and from 12.5
also t8110 (M2). From macOS 13 the M1 and M2 kernels are t8103 and t8112, and the kernels of newer chips start with
the first KDK that contains them: t6020 with 13.2, t8122 with 13.5, t6030 and t6031 with 14.1, t6041 and t8132 with
15.1, t8142 with 26.2, t6050 and t8140 with 26.3.1, and t8152 with 27.0.

The macOS 13 to 27 KDKs are the final releases (no betas or release candidates) of Apple's KDK packages
collected by [dortania/KdkSupportPkg](https://github.com/dortania/KdkSupportPkg/releases); every package's Apple
signature was checked before it was unpacked. When Apple shipped several builds of one version (such as a build
for newly released Macs), each kernel comes from the newest build of that version that contains it, so a version
can be listed with up to three builds. Version numbers come from the KDK itself: KdkSupportPkg lists build 22G2080
under 13.6.1, but its KDK and kernel are macOS 13.5.

The home page lists the macOS versions (with their XNU versions). Pick one to see its kernels, one per chip.
Each kernel gets:

- One page per type (struct / class / union / enum / typedef): a Vergilius-style definition with `//0x..`
  offsets, bit-field positions, arm64e `__ptrauth` qualifiers, anonymous structs/unions shown inline,
  C++ base classes, static members and member functions (with vtable offsets), where the type is defined
  (file:line), and "Used in" (the types that refer to it)
- An index per kind and an all-types page (search them with your browser's Find)
- Functions: address (unslid), size, source location, prototype (inline-only functions included)
- Global and file-scope variables: address, source location, declaration
- The symbol table (`nm` style): the dSYM's whole LC_SYMTAB, local symbols included

Source locations are the file and line recorded in the debug information. They are shown as plain text,
not as links to source code, because Apple does not publish the xnu sources for every KDK build.

## Old-browser compatibility

- HTML 4.01 Transitional; no CSS, JavaScript, frames or images; only HTML 3.2 presentational attributes
- ASCII-only files (non-ASCII characters become `&#NNN;`)
- Every link is relative and names its file down to `index.html`, so a downloaded copy can be browsed
  straight from disk (`file://`)
- The only external link is the credit to the Vergilius Project
- Long listings are split into pages of at most 1,000 entries, so no page is several MB
  (except `alltypes.html`, up to about 1.4 MB)
- Anchor names within a page stay unique even ignoring case, as HTML 4 requires (think `IOUserServer::Exit`
  and `::exit`)
- 5,555 pages (the home page, every version page, and the index page and 5 random pages of each kernel) pass
  HTML Tidy (HTML 4.01) with 0 warnings, and a check of all ~242 million internal links of the 10,181,151 pages
  found none broken

Note: `*.github.io` enforces HTTPS, so very old browsers without modern TLS cannot connect. For those,
clone the repository (the pages take about 37 GB) and open `docs/index.html` directly, or serve the site
from a custom domain with "Enforce HTTPS" turned off.

## Repository layout

```
kernels.json          kernels to include, SoC descriptions
tools/unpack_kdks.sh  unpack KDK .dmg files into KDK_<version>_<build>.kdk folders without installing them
tools/machodwarf.py   dependency-free Mach-O + DWARF (v2-v5) reader
tools/extract.py      KDK kernel -> data/<macOS>_<build>/<kernel>.json.gz
tools/build_site.py   data/ -> docs/ (static HTML)
data/                 extracted data (the site can be rebuilt from it without the KDKs)
docs/                 the generated site (served by GitHub Pages)
```

Only `/usr/bin/python3` (3.9 or later) is needed; there are no pip packages.

## Rebuilding the site / adding kernels

1. Download the KDK `.dmg` from [Apple Developer](https://developer.apple.com/download/all/?q=Kernel%20Debug%20Kit).
   Either install it (`/Library/Developer/KDKs/KDK_<version>_<build>.kdk`) or unpack it without installing.
   This unpacks every KDK `.dmg` in a folder into `<folder>/extracted/KDK_<version>_<build>.kdk`
   (packages not signed by Apple are refused, and KDKs already unpacked are skipped by build number):
   ```bash
   tools/unpack_kdks.sh /path/to/KDK-dmg-folder
   ```
   The files are stored with APFS transparent compression, which LLDB and the scripts read as usual: a
   macOS 11 KDK takes about 340 MB instead of 890 MB, a macOS 12 KDK about 0.7-0.9 GB instead of 2-2.3 GB.
   `--no-compress` (as the first argument) stores plain files. The folder name comes from the package, not
   from the `.dmg` name: Apple's `Kernel_Debug_Kit_12.5_build_21G83.dmg` is the macOS 12.5.1 KDK.
2. Add an entry to `kernels` in `kernels.json`. For a new SoC, also add its description to `socs`.
   The Apple silicon release kernels of a KDK are `kernel.release.t*` and `kernel.release.vmapple` in
   `System/Library/Kernels/`.
   ```json
   { "kdk": "KDK_13.0_22A380.kdk", "kernel": "kernel.release.t8112" }
   ```
3. Extract and build. If the KDKs are somewhere other than `/Library/Developer/KDKs`, name that folder with `--kdk-root`:
   ```bash
   python3 tools/extract.py -j 2 --kdk-root /path/to/KDK-dmg-folder/extracted
   ```
   ```bash
   python3 tools/build_site.py
   ```
4. Commit and push `data/` and `docs/`. GitHub Pages redeploys automatically a few minutes later.

`extract.py` skips JSON files that already exist (`--force` redoes them, `--only t8103` does one kernel).
`build_site.py --out DIR` writes the site to `DIR` instead of `docs/`.
A kernel takes about 15-45 seconds and 650-770 MB of memory. `build_site.py` keeps one kernel in memory at a
time (at most about 720 MB) and takes about an hour for the 903 kernels.

## GitHub Pages setup

In the repository's **Settings → Pages → Build and deployment**, set Source to **Deploy from a branch**,
the branch to **main** and the folder to **/docs**. Because of `docs/.nojekyll` the files are published
as they are, without Jekyll (so the pages of XNU type names starting with `_` are served too).
The site is then at `https://<user>.github.io/xnu_vergiliusproject/`.

## Size

Each kernel adds about 31-52 MB of HTML (about 8,600-14,100 files). The 903 kernels take about 37 GB
(about 10.2 million files), 37 times the 1 GB that GitHub documents as the limit of a published Pages site.
GitHub's deploy step has been seen to only warn about artifacts over 1 GB ("deployment might fail"), so
whether Pages takes the whole site can only be seen by deploying it. If it does not, the macOS versions have
to be split across several repositories (each its own Pages site under the same `github.io` address), or
identical pages shared between kernels.

Only the home page carries the build date, so a rebuild changes just the pages whose content changed. The
repository still grows with every batch of kernels, and a checkout of `docs/` takes about 62 GB of disk.

## Reading notes and limitations

The notation (offsets, bit-fields, `__ptrauth(KEY,ADDR,DISC)`, vtable offsets) is explained on the site's `about.html`.

- C's `_Bool` is shown as `bool`, and `struct X` and `class X` are treated as the same type, so the same
  header compiled in C and C++ compile units compares equal.
- When a name has several definitions (`#ifdef` differences and the like), all of them are shown, the most
  common first.
- Types defined inside functions and `static` variables inside functions are not included.
- Source locations are the paths recorded in the debug information. Files in the xnu source tree are shown
  relative to its top (`bsd/sys/signal.h`); `EXPORT_HDRS/` is the copy of the exported headers made during
  the build, `BUILD/` a file generated during the build (MIG, DriverKit `.iig` and so on), and `SDK/` a header
  from the SDK.

## Verification

- Size, member names, bit offsets and bit-field widths compared with LLDB (SBType API), leaving out the
  `_vptr$` members, which LLDB does not list as fields:
  - Each of the 811 macOS 13 to 27 kernels: 300 random structs/unions/classes and key types (`proc`, `task`,
    `thread`, `ipc_port`, `vnode`, `IOService`, ...), 302-307 types per kernel. All match, except that in the
    93 kernels whose sample includes `struct c_segment`, LLDB adds an unnamed bit-field of 14 or 11 bits that
    is not in the debug information. It stands for the padding before `c_reserved`, which does not fit in the
    rest of its 32-bit unit and so starts at the next one.
  - Every struct/union/class with one definition and a plain (not nested, not template) name, about
    4,100-5,500 per kernel, in the 48 kernels of 9 KDKs from 11.0.1 to 27.0.1: no differences besides that
    padding field.
  - The random sample in macOS 11 and 12 kernels: 11.0.1 t8020 309/309, 11.1 t8020 309/309, 11.3 t8101
    309/309, 11.7.9 t8101 309/309, 12.0.1 vmapple 309/309, 12.5 t8110 308/308 and 12.6 t8020 308/308 match.
- Function and variable addresses compared with the symbol table in all 903 kernels (18.4 million function and
  12.3 million variable entries in all): every address is the address of a symbol. All functions but 2 and
  99.95% of the variables are at the symbol of their own name, or at a local symbol renamed by LTO or the
  compiler (such as `_pmap_interrupts_disable.5648` or `_qsort.specialized.1`). The other variables are
  constants merged with an identical one, at that one's symbol (such as `_inm_modestrs` at `_in6m_modestrs`).
