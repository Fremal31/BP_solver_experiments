#!/usr/bin/env bash
# Fetch and build the SAT/ILP/CP solvers used by the framework.
#
# Produces binaries in this directory (experiments/solver_exec/) with
# versioned names so existing 2024 binaries are preserved:
#
#   kissat_sc2025          (SAT Comp 2025 silver, sequential)
#   cadical_sc2025         (SAT Comp 2025 UNSAT gold)
#   ae_kissat_mab          (SAT Comp 2025 SAT gold)
#   tassat                 (incomplete SLS solver)
#   glucose                (stable baseline)
#   highs                  (ILP)
#   breakid                (symmetry breaker, Devriendt 2016 / meelgroup fork)
#   satsuma                (structure-based symmetry breaker, Anders et al. 2024)
#
# OR-Tools CP-SAT is installed via pip (handled separately) and is not
# fetched here.
#
# Usage:
#   ./fetch_solvers.sh                 # build everything
#   ./fetch_solvers.sh kissat tassat   # build only named targets
#
# Re-runs are idempotent: existing binaries are not rebuilt unless the
# corresponding source tree is missing.

set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
SRC_DIR="${HERE}/src"
mkdir -p "${SRC_DIR}"

CPU_COUNT="$(nproc 2>/dev/null || echo 4)"

log()  { printf '\033[1;34m[fetch_solvers]\033[0m %s\n' "$*"; }
fail() { printf '\033[1;31m[fetch_solvers] ERROR:\033[0m %s\n' "$*" >&2; exit 1; }

# -----------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------

# Download URL into the src dir and unpack. Skips if already unpacked.
fetch_archive() {
    local name="$1"; local url="$2"; local archive="$3"
    local dest="${SRC_DIR}/${name}"
    if [[ -d "${dest}" ]]; then
        log "${name}: source already present, skipping download"
        return
    fi
    log "${name}: downloading ${url}"
    curl -fSL --retry 3 -o "${SRC_DIR}/${archive}" "${url}"
    mkdir -p "${dest}"
    tar -xf "${SRC_DIR}/${archive}" -C "${dest}" --strip-components=1 \
        || tar -xf "${SRC_DIR}/${archive}" -C "${dest}"
    rm -f "${SRC_DIR}/${archive}"
}

# Clone a git repo into the src dir. Skips if already cloned.
git_clone() {
    local name="$1"; local url="$2"; local ref="${3:-}"
    local dest="${SRC_DIR}/${name}"
    if [[ -d "${dest}" ]]; then
        log "${name}: clone already present, skipping"
        return
    fi
    log "${name}: cloning ${url}"
    git clone --depth 1 ${ref:+--branch "${ref}"} "${url}" "${dest}"
}

# -----------------------------------------------------------------------
# Build targets
# -----------------------------------------------------------------------

build_ae_kissat_mab() {
    [[ -x "${HERE}/ae_kissat_mab" ]] && { log "ae_kissat_mab: already built"; return; }
    fetch_archive ae_kissat_mab \
        "https://satcompetition.github.io/2025/downloads/solvers/main/AE_kissat2025_MAB.tar.xz" \
        AE_kissat2025_MAB.tar.xz
    cd "${SRC_DIR}/ae_kissat_mab"
    if [[ -x ./starexec_build ]]; then
        ./starexec_build
    else
        # Use ';' not '&&': Kissat/CaDiCaL configure scripts return
        # non-zero when src/makefile already exists from a previous
        # extraction, but the build is still valid and 'make' must run.
        ./configure || true
        make -j"${CPU_COUNT}"
    fi
    # SAT Comp packages place the solver binary at ./bin/<name> or ./build/<name>
    local bin
    bin="$(find . -maxdepth 4 -type f -executable -name 'kissat*' | head -1)" \
        || fail "ae_kissat_mab: built binary not found"
    cp "${bin}" "${HERE}/ae_kissat_mab"
    chmod +x "${HERE}/ae_kissat_mab"
    log "ae_kissat_mab: installed"
}

build_kissat_sc2025() {
    [[ -x "${HERE}/kissat_sc2025" ]] && { log "kissat_sc2025: already built"; return; }
    fetch_archive kissat_sc2025 \
        "https://satcompetition.github.io/2025/downloads/solvers/main/kissat-public.tar.xz" \
        kissat-public.tar.xz
    cd "${SRC_DIR}/kissat_sc2025"
    if [[ -x ./starexec_build ]]; then
        ./starexec_build
    else
        # Use ';' not '&&': Kissat/CaDiCaL configure scripts return
        # non-zero when src/makefile already exists from a previous
        # extraction, but the build is still valid and 'make' must run.
        ./configure || true
        make -j"${CPU_COUNT}"
    fi
    local bin
    bin="$(find . -maxdepth 4 -type f -executable -name 'kissat*' | head -1)" \
        || fail "kissat_sc2025: built binary not found"
    cp "${bin}" "${HERE}/kissat_sc2025"
    chmod +x "${HERE}/kissat_sc2025"
    log "kissat_sc2025: installed"
}

build_cadical_sc2025() {
    [[ -x "${HERE}/cadical_sc2025" ]] && { log "cadical_sc2025: already built"; return; }
    fetch_archive cadical_sc2025 \
        "https://satcompetition.github.io/2025/downloads/solvers/main/cadical-sc2025.tar.xz" \
        cadical-sc2025.tar.xz
    cd "${SRC_DIR}/cadical_sc2025"
    if [[ -x ./starexec_build ]]; then
        ./starexec_build
    else
        # Use ';' not '&&': Kissat/CaDiCaL configure scripts return
        # non-zero when src/makefile already exists from a previous
        # extraction, but the build is still valid and 'make' must run.
        ./configure || true
        make -j"${CPU_COUNT}"
    fi
    local bin
    bin="$(find . -maxdepth 4 -type f -executable -name 'cadical*' | head -1)" \
        || fail "cadical_sc2025: built binary not found"
    cp "${bin}" "${HERE}/cadical_sc2025"
    chmod +x "${HERE}/cadical_sc2025"
    log "cadical_sc2025: installed"
}

build_tassat() {
    [[ -x "${HERE}/tassat" ]] && { log "tassat: already built"; return; }
    git_clone tassat https://github.com/solimul/tassat.git
    cd "${SRC_DIR}/tassat"
    ./configure.sh && make -j"${CPU_COUNT}"
    local bin
    bin="$(find . -maxdepth 3 -type f -executable -name 'tassat' | head -1)" \
        || fail "tassat: built binary not found"
    cp "${bin}" "${HERE}/tassat"
    chmod +x "${HERE}/tassat"
    log "tassat: installed"
}

build_glucose() {
    [[ -x "${HERE}/glucose" ]] && { log "glucose: already built"; return; }
    git_clone glucose https://github.com/audemard/glucose.git
    cd "${SRC_DIR}/glucose/simp"
    make r -j"${CPU_COUNT}"
    local bin
    bin="$(find . -maxdepth 2 -type f -executable -name 'glucose*' | head -1)" \
        || fail "glucose: built binary not found"
    cp "${bin}" "${HERE}/glucose"
    chmod +x "${HERE}/glucose"
    log "glucose: installed"
}

build_highs() {
    [[ -x "${HERE}/highs" ]] && { log "highs: already built"; return; }
    git_clone highs https://github.com/ERGO-Code/HiGHS.git
    cd "${SRC_DIR}/highs"
    mkdir -p build && cd build
    cmake -DFAST_BUILD=ON -DCMAKE_BUILD_TYPE=Release ..
    cmake --build . --parallel "${CPU_COUNT}"
    local bin
    bin="$(find . -maxdepth 3 -type f -executable -name 'highs' | head -1)" \
        || fail "highs: built binary not found"
    cp "${bin}" "${HERE}/highs"
    chmod +x "${HERE}/highs"
    log "highs: installed"
}

build_breakid() {
    [[ -x "${HERE}/breakid" ]] && { log "breakid: already built"; return; }
    git_clone breakid https://github.com/meelgroup/breakid.git
    cd "${SRC_DIR}/breakid"
    mkdir -p build && cd build
    cmake -DCMAKE_BUILD_TYPE=Release ..
    cmake --build . --parallel "${CPU_COUNT}"
    local bin
    bin="$(find . -maxdepth 3 -type f -executable -name 'breakid' | head -1)" \
        || fail "breakid: built binary not found"
    cp "${bin}" "${HERE}/breakid"
    chmod +x "${HERE}/breakid"
    log "breakid: installed"
}

build_satsuma() {
    [[ -x "${HERE}/satsuma" ]] && { log "satsuma: already built"; return; }
    git_clone satsuma https://github.com/markusa4/satsuma.git
    cd "${SRC_DIR}/satsuma"
    cmake -DCMAKE_BUILD_TYPE=Release .
    make satsuma -j"${CPU_COUNT}"
    local bin
    bin="$(find . -maxdepth 3 -type f -executable -name 'satsuma' | head -1)" \
        || fail "satsuma: built binary not found"
    cp "${bin}" "${HERE}/satsuma"
    chmod +x "${HERE}/satsuma"
    log "satsuma: installed"
}

# -----------------------------------------------------------------------
# Driver
# -----------------------------------------------------------------------

ALL_TARGETS=(ae_kissat_mab kissat_sc2025 cadical_sc2025 tassat glucose highs breakid satsuma)

if [[ $# -eq 0 ]]; then
    TARGETS=("${ALL_TARGETS[@]}")
else
    TARGETS=("$@")
fi

for t in "${TARGETS[@]}"; do
    case "${t}" in
        ae_kissat_mab|aekissat|aekissatmab) build_ae_kissat_mab ;;
        kissat|kissat_sc2025|kissat-public) build_kissat_sc2025 ;;
        cadical|cadical_sc2025)              build_cadical_sc2025 ;;
        tassat)                              build_tassat ;;
        glucose)                             build_glucose ;;
        highs)                               build_highs ;;
        breakid)                             build_breakid ;;
        satsuma)                             build_satsuma ;;
        *) fail "unknown target: ${t}" ;;
    esac
done

log "done. Binaries in: ${HERE}"
log "Verify a quick run, e.g.: ${HERE}/tassat /path/to/instance.cnf"
