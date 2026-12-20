#!/bin/bash
# Unpack every Kernel Debug Kit .dmg in a folder without installing it.
# The package payload (what the installer would put in /Library/Developer/KDKs)
# goes to <output>/KDK_<version>_<build>.kdk; packages not signed by Apple are
# refused.  Already unpacked KDKs are skipped.
#
# The files are written with the transparent compression of APFS/HFS+, which
# makes a KDK about 2.6 times smaller on disk (macOS 12 KDKs: 2 GB -> 0.8 GB).
# Every program, LLDB and tools/extract.py included, reads them as usual.
# --no-compress writes them as plain files.
#
#   tools/unpack_kdks.sh ~/Downloads/KDKs                 # -> ~/Downloads/KDKs/extracted
#   tools/unpack_kdks.sh ~/Downloads/KDKs /Volumes/x/KDKs
#   tools/unpack_kdks.sh --no-compress ~/Downloads/KDKs
#
# Then: python3 tools/extract.py --kdk-root <output>
set -u
compress=1
if [ "${1:-}" = --no-compress ]; then compress=0; shift; fi
if [ $# -lt 1 ] || [ $# -gt 2 ]; then
    echo "usage: $0 [--no-compress] <folder with KDK .dmg files> [output folder]" >&2
    exit 2
fi
SRC=$(cd "$1" && pwd) || exit 1
OUT=${2:-$SRC/extracted}
mkdir -p "$OUT" || exit 1
OUT=$(cd "$OUT" && pwd)
TMP=$OUT/.expand_tmp
MNT=$(mktemp -d "${TMPDIR:-/tmp}/kdkmnt.XXXXXX") || exit 1
status=0

finish() {
    local loc name payloads copy
    # From macOS 15.4 the package has two components, KDK.pkg (the kernels) and
    # KDK_SDK.pkg (a few SDK files).  Both install into the same KDK folder, so
    # their payloads are merged there, as the installer does.
    payloads=("$TMP"/*.pkg/Payload)
    loc=$(grep -ho 'install-location="[^"]*"' "$TMP"/*.pkg/PackageInfo </dev/null 2>/dev/null | sort -u)
    if [ ${#payloads[@]} -eq 0 ] || [ "$(printf '%s\n' "$loc" | grep -c .)" -ne 1 ]; then
        echo "FAIL: expected payloads with one install location, found: ${loc//$'\n'/ }"; return 1
    fi
    loc=${loc#install-location=\"}
    loc=${loc%\"}
    name=$(basename "$loc")
    case "$name" in
        KDK_*.kdk) ;;
        *) echo "FAIL: unexpected install location '$loc'"; return 1 ;;
    esac
    if [ -e "$OUT/$name" ]; then echo "FAIL: $OUT/$name already exists"; return 1; fi
    if [ $compress = 1 ]; then
        # A real copy: a clone on the same volume would stay uncompressed.
        copy=(ditto --noclone --hfsCompression)
    else
        copy=(ditto)
    fi
    # The copy goes to a .partial folder first so that an interrupted run is not
    # taken for a finished KDK by the next one.
    rm -rf "$OUT/$name.partial"
    if ! "${copy[@]}" "${payloads[@]}" "$OUT/$name.partial"; then
        rm -rf "$OUT/$name.partial"
        echo "FAIL: cannot copy the payload to $OUT/$name"
        return 1
    fi
    mv "$OUT/$name.partial" "$OUT/$name" || return 1
    echo "ok    $name"
}

shopt -s nullglob
for dmg in "$SRC"/*.dmg; do
    # Apple names them Kernel_Debug_Kit_<version>_build_<build>.dmg, though not
    # always with "build_" or the right version (the 21G83 image says 12.5, its
    # package installs KDK_12.5.1_21G83.kdk), so look for the build number alone.
    build=$(basename "$dmg" | sed -nE 's/^.*_([0-9]+[A-Z][0-9]+[a-z]?)\.dmg$/\1/p')
    if [ -n "$build" ]; then
        done_kdks=("$OUT"/KDK_*_"$build".kdk)
        if [ ${#done_kdks[@]} -gt 0 ]; then
            echo "skip  $(basename "${done_kdks[0]}") (already unpacked)"; continue
        fi
    fi
    if [ -e "$TMP" ]; then echo "FAIL: $TMP is left from an earlier run; remove it first"; status=1; break; fi
    if ! hdiutil attach -nobrowse -readonly -noautoopen -mountpoint "$MNT" "$dmg" >/dev/null 2>&1; then
        echo "FAIL: cannot attach $dmg"; status=1; continue
    fi
    ok=0
    pkgs=("$MNT"/*.pkg)
    if [ ${#pkgs[@]} -ne 1 ]; then
        echo "FAIL: expected one .pkg in $(basename "$dmg"), found ${#pkgs[@]}"
    elif ! pkgutil --check-signature "${pkgs[0]}" 2>/dev/null | grep -q 'Status: signed Apple Software'; then
        echo "FAIL: $(basename "$dmg") is not signed by Apple"
    elif pkgutil --expand-full "${pkgs[0]}" "$TMP"; then
        ok=1
    else
        echo "FAIL: cannot expand $(basename "${pkgs[0]}") from $(basename "$dmg")"
    fi
    hdiutil detach -quiet "$MNT" || hdiutil detach -force -quiet "$MNT"
    if [ $ok = 1 ]; then
        finish || status=1
    else
        status=1
    fi
    rm -rf "$TMP"
done
rmdir "$MNT" 2>/dev/null
exit $status
