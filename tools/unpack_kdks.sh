#!/bin/bash
# Unpack every Kernel Debug Kit .dmg in a folder without installing it.
# The package payload (what the installer would put in /Library/Developer/KDKs)
# goes to <output>/KDK_<version>_<build>.kdk; packages not signed by Apple are
# refused.  Already unpacked KDKs are skipped.
#
#   tools/unpack_kdks.sh ~/Downloads/KDKs                 # -> ~/Downloads/KDKs/extracted
#   tools/unpack_kdks.sh ~/Downloads/KDKs /Volumes/x/KDKs
#
# Then: python3 tools/extract.py --kdk-root <output>
set -u
if [ $# -lt 1 ] || [ $# -gt 2 ]; then
    echo "usage: $0 <folder with KDK .dmg files> [output folder]" >&2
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
    local loc name
    loc=$(grep -ho 'install-location="[^"]*"' "$TMP"/*.pkg/PackageInfo 2>/dev/null | head -1)
    loc=${loc#install-location=\"}
    loc=${loc%\"}
    name=$(basename "$loc")
    case "$name" in
        KDK_*.kdk) ;;
        *) echo "FAIL: unexpected install location '$loc'"; return 1 ;;
    esac
    if [ -e "$OUT/$name" ]; then echo "FAIL: $OUT/$name already exists"; return 1; fi
    mv "$TMP"/*.pkg/Payload "$OUT/$name" || return 1
    rm -rf "$TMP"
    echo "ok    $name"
}

shopt -s nullglob
for dmg in "$SRC"/*.dmg; do
    # Apple names them Kernel_Debug_Kit_<version>_build_<build>.dmg
    want=$(basename "$dmg" | sed -E 's/.*_([0-9.]+)_build_([0-9A-Za-z]+)\.dmg$/KDK_\1_\2.kdk/')
    if [ -d "$OUT/$want" ]; then echo "skip  $want (already unpacked)"; continue; fi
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
        rm -rf "$TMP"
    fi
done
rmdir "$MNT" 2>/dev/null
exit $status
