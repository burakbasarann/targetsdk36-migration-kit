#!/usr/bin/env bash
# check_so_alignment.sh - verify every native library in an APK/AAB/directory
# is aligned for 16 KB memory pages.
#
# Apps with native code targeting API 36 must load on devices that use 16 KB
# pages. A library whose LOAD segments are aligned to 4 KB (2**12) fails to
# load there, and the failure does NOT reproduce on a normal 4 KB emulator -
# which is why this check belongs in CI rather than in manual QA.
#
# Usage:
#   ./tools/check_so_alignment.sh app-release.apk
#   ./tools/check_so_alignment.sh app/build/outputs/bundle/release/app.aab
#   ./tools/check_so_alignment.sh path/to/jniLibs
#
# Exit codes: 0 all good, 1 misaligned library found, 2 setup problem.
#
# Requires llvm-readelf or readelf on PATH (both ship with the NDK).

set -euo pipefail

TARGET="${1:-}"
if [[ -z "$TARGET" ]]; then
    echo "usage: $0 <apk|aab|directory>" >&2
    exit 2
fi
if [[ ! -e "$TARGET" ]]; then
    echo "not found: $TARGET" >&2
    exit 2
fi

READELF=""
for candidate in llvm-readelf readelf; do
    if command -v "$candidate" >/dev/null 2>&1; then
        READELF="$candidate"
        break
    fi
done
if [[ -z "$READELF" ]]; then
    echo "need llvm-readelf or readelf on PATH." >&2
    echo "The NDK ships one at:" >&2
    echo "  \$ANDROID_NDK/toolchains/llvm/prebuilt/*/bin/llvm-readelf" >&2
    exit 2
fi

WORKDIR=""
cleanup() { [[ -n "$WORKDIR" && -d "$WORKDIR" ]] && rm -rf "$WORKDIR"; }
trap cleanup EXIT

SEARCH_ROOT="$TARGET"
case "$TARGET" in
    *.apk|*.aab|*.zip)
        command -v unzip >/dev/null 2>&1 || { echo "need unzip" >&2; exit 2; }
        WORKDIR="$(mktemp -d)"
        unzip -q -o "$TARGET" '*.so' -d "$WORKDIR" || true
        SEARCH_ROOT="$WORKDIR"
        ;;
esac

mapfile -t LIBS < <(find "$SEARCH_ROOT" -type f -name '*.so' | sort)

if [[ ${#LIBS[@]} -eq 0 ]]; then
    echo "No .so files found in $TARGET."
    echo "If this is your release artifact, the 16 KB requirement does not apply."
    exit 0
fi

# 64-bit ABIs are the ones that must be 16 KB aligned.
is_64bit() {
    [[ "$1" == *arm64-v8a* || "$1" == *x86_64* || "$1" == *riscv64* ]]
}

fail=0
checked=0
skipped=0

printf '%-58s %-12s %s\n' "LIBRARY" "ALIGN" "RESULT"
printf '%.0s-' {1..90}; printf '\n'

for lib in "${LIBS[@]}"; do
    rel="${lib#"$SEARCH_ROOT"/}"

    if ! is_64bit "$rel"; then
        printf '%-58s %-12s %s\n' "$rel" "-" "skipped (32-bit ABI)"
        skipped=$((skipped + 1))
        continue
    fi

    # Smallest alignment across LOAD segments is what decides loadability.
    aligns="$("$READELF" --program-headers "$lib" 2>/dev/null \
        | awk '/LOAD/ { print $NF }' | grep -E '^0x|^2\*\*' || true)"

    if [[ -z "$aligns" ]]; then
        printf '%-58s %-12s %s\n' "$rel" "?" "could not read LOAD segments"
        fail=1
        continue
    fi

    worst=0
    for a in $aligns; do
        case "$a" in
            2\*\**) value=$((1 << ${a#2\*\*})) ;;
            0x*)    value=$((a)) ;;
            *)      value=0 ;;
        esac
        if [[ $worst -eq 0 || $value -lt $worst ]]; then
            worst=$value
        fi
    done

    checked=$((checked + 1))
    if [[ $worst -ge 16384 ]]; then
        printf '%-58s %-12s %s\n' "$rel" "$worst" "ok"
    else
        printf '%-58s %-12s %s\n' "$rel" "$worst" "MISALIGNED - needs >= 16384"
        fail=1
    fi
done

printf '%.0s-' {1..90}; printf '\n'
echo "checked: $checked   skipped: $skipped   result: $([[ $fail -eq 0 ]] && echo PASS || echo FAIL)"

if [[ $fail -ne 0 ]]; then
    cat <<'EOF'

How to fix:
  1. Build with NDK r28 or newer, which defaults to 16 KB alignment.
  2. On older NDKs, pass the linker flag explicitly:
       -Wl,-z,max-page-size=16384
     In Gradle:
       externalNativeBuild { cmake { arguments "-DANDROID_SUPPORT_FLEXIBLE_PAGE_SIZES=ON" } }
  3. Prebuilt third-party .so files you do not compile must be replaced with a
     16 KB-aligned build from the vendor. You cannot fix these yourself.
  4. Re-run this script against the release artifact, not the source tree -
     that is what Play receives.
EOF
fi

exit "$fail"
