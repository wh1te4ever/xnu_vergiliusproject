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

94 release kernels for Apple silicon (arm64e) from 32 macOS builds, macOS 11.0.1 to 13.0. Development and
KASAN builds and Intel (x86_64) kernels are not included.

| Kernel | Board configuration | SoC |
|---|---|---|
| `kernel.release.t8020` | T8020 (macOS 11), T8020_T8027_T8028 (macOS 12) | Apple A12Z (Developer Transition Kit) |
| `kernel.release.t8101` | T8101 (macOS 11), T8101_T8103 (macOS 12) | Apple M1 |
| `kernel.release.t8103` | T8103 | Apple M1 (the kernel's name from macOS 13) |
| `kernel.release.t6000` | T6000 | Apple M1 Pro / M1 Max / M1 Ultra |
| `kernel.release.t8110` | T8110_T8112 | Apple M2 (the kernel's name in macOS 12) |
| `kernel.release.vmapple` | VMAPPLE | Apple virtual machine (Virtualization.framework) |

| macOS | XNU | Kernels (`kernel.release.*`) |
|---|---|---|
| 11.0.1 (20B29) | xnu-7195.50.7 | t8020 |
| 11.1 (20C69) | xnu-7195.60.75 | t8020 |
| 11.2 (20D64) | xnu-7195.81.3 | t8020 |
| 11.2.1 (20D74) | xnu-7195.81.3 | t8020 |
| 11.2.2 (20D80) | xnu-7195.81.3 | t8020 |
| 11.2.3 (20D91) | xnu-7195.81.3 | t8020 |
| 11.3 (20E232) | xnu-7195.101.1 | t8101 |
| 11.4 (20F71) | xnu-7195.121.3 | t8101 |
| 11.5 (20G70) | xnu-7195.141.2 | t8101 |
| 11.5.2 (20G95) | xnu-7195.141.2 | t8101 |
| 11.6.3 (20G415) | xnu-7195.141.19 | t8101 |
| 11.6.4 (20G417) | xnu-7195.141.19 | t8101 |
| 11.6.5 (20G527) | xnu-7195.141.26 | t8101 |
| 11.7.9 (20G1426) | xnu-7195.141.49.702.12 | t8101 |
| 12.0.1 (21A559) | xnu-8019.41.5 | t8101, t6000, t8020, vmapple |
| 12.1 (21C52) | xnu-8019.61.5 | t8101, t6000, t8020, vmapple |
| 12.2 (21D49) | xnu-8019.80.24 | t8101, t6000, t8020, vmapple |
| 12.2.1 (21D62) | xnu-8019.80.24 | t8101, t6000, t8020, vmapple |
| 12.3 (21E230) | xnu-8020.101.4 | t8101, t6000, t8020, vmapple |
| 12.3.1 (21E258) | xnu-8020.101.4 | t8101, t6000, t8020, vmapple |
| 12.4 (21F79) | xnu-8020.121.3 | t8101, t6000, t8020, vmapple |
| 12.5 (21G72) | xnu-8020.140.41 | t8101, t6000, t8110, t8020, vmapple |
| 12.5.1 (21G83) | xnu-8020.141.5 | t8101, t6000, t8110, t8020, vmapple |
| 12.6 (21G115) | xnu-8020.140.49 | t8101, t6000, t8110, t8020, vmapple |
| 12.6.8 (21G725) | xnu-8020.240.18.702.13 | t8101, t6000, t8110, t8020, vmapple |
| 12.7 (21G816) | xnu-8020.240.18.703.5 | t8101, t6000, t8110, t8020, vmapple |
| 12.7.1 (21G920) | xnu-8020.240.18.704.15 | t8101, t6000, t8110, t8020, vmapple |
| 12.7.2 (21G1974) | xnu-8020.240.18.705.10 | t8101, t6000, t8110, t8020, vmapple |
| 12.7.3 (21H1015) | xnu-8020.240.18.706.2 | t8101, t6000, t8110, t8020, vmapple |
| 12.7.4 (21H1123) | xnu-8020.240.18.707.4 | t8101, t6000, t8110, t8020, vmapple |
| 12.7.6 (21H1320) | xnu-8020.240.18.709.2 | t8101, t6000, t8110, t8020, vmapple |
| 13.0 (22A380) | xnu-8792.41.9 | t8103, t6000 |

The macOS 11.0.1 to 11.2.3 KDKs contain only one Apple silicon kernel, for the DTK (t8020), and the 11.3 to
11.7.9 KDKs only one, for the M1 (t8101). The macOS 12 KDKs contain t8101, t6000, t8020 and vmapple, and from 12.5
also t8110 (M2). For macOS 13.0 only t8103 and t6000 are included so far.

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
  (except `alltypes.html`, up to about 860 KB)
- Anchor names within a page stay unique even ignoring case, as HTML 4 requires (think `IOUserServer::Exit`
  and `::exit`)
- 598 random pages pass HTML Tidy (HTML 4.01) with 0 warnings, and a check of all ~21.3 million internal links
  of the 875,579 pages found none broken

Note: `*.github.io` enforces HTTPS, so very old browsers without modern TLS cannot connect. For those,
clone the repository (the pages take about 3 GB) and open `docs/index.html` directly, or serve the site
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
A kernel takes about 15-40 seconds and about 650 MB of memory. `build_site.py` keeps one kernel in memory at a
time (at most about 430 MB) and takes about 8-12 minutes for the 94 kernels.

## GitHub Pages setup

In the repository's **Settings → Pages → Build and deployment**, set Source to **Deploy from a branch**,
the branch to **main** and the folder to **/docs**. Because of `docs/.nojekyll` the files are published
as they are, without Jekyll (so the pages of XNU type names starting with `_` are served too).
The site is then at `https://<user>.github.io/xnu_vergiliusproject/`.

## Size

Each kernel adds about 29-36 MB of HTML (about 8,500-9,800 files). The 94 kernels take about 3.0 GB
(about 876,000 files), three times the 1 GB that GitHub documents as the limit of a published Pages site.
GitHub's deploy step has been seen to only warn about artifacts over 1 GB ("deployment might fail"), so
whether Pages takes the whole site can only be seen by deploying it. If it does not, the macOS versions have
to be split across several repositories (each its own Pages site under the same `github.io` address), or
identical pages shared between kernels.

Only the home page carries the build date, so a rebuild changes just the pages whose content changed. The
repository still grows with every batch of kernels, and a checkout of `docs/` takes about 5 GB of disk.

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

- Size, member names, bit offsets and bit-field widths of 300 random structs/unions/classes and of key types
  (`proc`, `task`, `thread`, `ipc_port`, `vnode`, `IOService`, ...) compared with LLDB (SBType API):
  13.0 t8103 307/307, 11.0.1 t8020 309/309, 11.1 t8020 309/309, 11.3 t8101 309/309, 11.7.9 t8101 309/309,
  12.0.1 vmapple 309/309, 12.5 t8110 308/308 and 12.6 t8020 308/308 match (leaving out the `_vptr$` members,
  which LLDB does not list as fields)
- Function and variable addresses compared with the symbol table: about 99.9% match. The rest are local
  symbols renamed by LTO (such as `_pmap_interrupts_disable.5648`), and they match those symbols' addresses
