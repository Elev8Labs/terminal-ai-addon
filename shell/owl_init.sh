# Owl Terminal AI — loaded from the user shell rc after they grant install permission.
# Defines owl so it attaches to *this* shell instead of replacing it.

if [[ -z "${OWL_ROOT:-}" ]]; then
    _OWL_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
    OWL_ROOT="$_OWL_ROOT"
fi

if [[ -z "${OWL_PYTHON:-}" ]]; then
    if command -v python3 >/dev/null 2>&1; then
        OWL_PYTHON="$(command -v python3)"
    else
        OWL_PYTHON="$(command -v python 2>/dev/null || true)"
    fi
fi

OWL() {
    # shellcheck disable=SC1091
    source "${OWL_ROOT}/shell/owl_hook.sh" "$@"
}

owl() {
    OWL "$@"
}
