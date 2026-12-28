# Sourced by launch-comfyui.sh (and pixelmon's install.sh; the same file in both repos): which AMD card is this, and what does it need?
# Sets AMD_GFX (e.g. gfx1032, empty if unknown) and AMD_FAMILY (legacy | modern).
#   legacy = RX 6000 series (gfx103x): the settings pixelmon was built and tested on (RX 6600)
#   modern = everything else, RX 7000 / 9000 included: current ROCm wheels, no --lowvram
# The FIRST card counts, the one HIP_VISIBLE_DEVICES=0 picks. Not the one with the most memory: a laptop's
# built-in GPU can report half the system RAM as its own.

amd_gfx() {
    local f v
    for f in "${KFD_TOPOLOGY:-/sys/class/kfd/kfd/topology}"/nodes/*/properties; do
        [ -r "$f" ] || continue
        v="$(awk '$1 == "gfx_target_version" { print $2 }' "$f")"
        [ "${v:-0}" -gt 0 ] 2>/dev/null || continue            # 0 = the CPU
        # 100302 -> gfx1032, 120001 -> gfx1201, 90010 -> gfx90a: the last two parts are hex digits
        printf 'gfx%d%x%x\n' $((v / 10000)) $((v / 100 % 100)) $((v % 100))
        return
    done
    if command -v rocminfo >/dev/null 2>&1; then               # WSL has no /sys/class/kfd
        rocminfo 2>/dev/null | awk '$1 == "Name:" && $2 ~ /^gfx/ { print $2; exit }' || true
    fi
}

AMD_GFX="$(amd_gfx)"
case "$AMD_GFX" in
    gfx103?) AMD_FAMILY=legacy ;;
    *)       AMD_FAMILY=modern ;;
esac
