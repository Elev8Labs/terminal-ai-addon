# Owl Terminal AI — sourced by the owl() function into the current bash session.
# Do not execute this file directly.

_owl_root() {
    if [[ -n "${OWL_ROOT:-}" ]]; then
        printf '%s' "$OWL_ROOT"
        return
    fi
    local src="${BASH_SOURCE[0]}"
    if command -v python3 >/dev/null 2>&1; then
        python3 -c "import os,sys; print(os.path.dirname(os.path.dirname(os.path.realpath(sys.argv[1]))))" "$src"
    else
        local dir
        dir="$(cd "$(dirname "$src")/.." && pwd)"
        printf '%s' "$dir"
    fi
}

_owl_python() {
    if [[ -n "${OWL_PYTHON:-}" && -x "${OWL_PYTHON}" ]]; then
        printf '%s' "$OWL_PYTHON"
        return
    fi
    local root
    root="$(_owl_root)"
    if [[ -x "${root}/.venv/bin/python" ]]; then
        printf '%s' "${root}/.venv/bin/python"
        return
    fi
    if command -v python3 >/dev/null 2>&1; then
        command -v python3
    else
        command -v python
    fi
}

_owl_cleanup_session() {
    if [[ -n "${OWL_SESSION_DIR:-}" && -d "${OWL_SESSION_DIR}" ]]; then
        rm -rf "${OWL_SESSION_DIR}"
    fi
}

_owl_deactivate() {
    local status=$?
    local pid

    if [[ -z "${_OWL_ACTIVE:-}" ]]; then
        return "$status"
    fi

    trap - EXIT
    unset _OWL_ACTIVE

    if [[ "${_OWL_PROMPT_IS_ARRAY:-0}" == "1" ]]; then
        local -a _owl_kept=()
        local _owl_item
        for _owl_item in "${PROMPT_COMMAND[@]}"; do
            if [[ "$_owl_item" != "_owl_postexec" ]]; then
                _owl_kept+=("$_owl_item")
            fi
        done
        PROMPT_COMMAND=("${_owl_kept[@]}")
    else
        PROMPT_COMMAND="${_OWL_OLD_PROMPT_COMMAND-}"
    fi

    if [[ -n "${_OWL_OLD_PS0_SET:-}" ]]; then
        PS0="$_OWL_OLD_PS0"
    else
        unset PS0
    fi

    if [[ -n "${_OWL_TEE_STARTED:-}" ]]; then
        exec 1>&3 2>&4
        exec 3>&- 4>&-
        unset _OWL_TEE_STARTED
    fi

    if [[ -n "${OWL_SESSION_DIR:-}" && -f "${OWL_SESSION_DIR}/sidecar.pid" ]]; then
        pid="$(cat "${OWL_SESSION_DIR}/sidecar.pid" 2>/dev/null || true)"
        if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
            : > "${OWL_SESSION_DIR}/stop" 2>/dev/null || true
            # Give Owl time to archive its transcript before the temp session is removed.
            local _owl_wait
            for ((_owl_wait = 0; _owl_wait < 50; _owl_wait++)); do
                kill -0 "$pid" 2>/dev/null || break
                sleep 0.1
            done
            if kill -0 "$pid" 2>/dev/null; then
                kill "$pid" 2>/dev/null || true
            fi
        fi
    fi

    _owl_cleanup_session

    unset _OWL_SKIP _OWL_LAST_HISTCMD _OWL_PROMPT_IS_ARRAY
    unset _OWL_OLD_PROMPT_COMMAND _OWL_OLD_PS0 _OWL_OLD_PS0_SET
    unset OWL_SESSION_DIR

    echo "🦉 Owl stopped. This terminal is unchanged."
    return "$status"
}

_owl_on_shell_exit() {
    _owl_deactivate
}

_owl_preexec() {
    [[ -n "${_OWL_ACTIVE:-}" && -n "${OWL_SESSION_DIR:-}" ]] || return 0
    if [[ ! -f "${OWL_SESSION_DIR}/tracking.on" ]]; then
        rm -f "${OWL_SESSION_DIR}/pending"
        return 0
    fi
    local log="${OWL_SESSION_DIR}/output.log"
    if [[ -f "$log" ]]; then
        wc -c < "$log" | tr -d '[:space:]' > "${OWL_SESSION_DIR}/offset"
    else
        echo 0 > "${OWL_SESSION_DIR}/offset"
    fi
    : > "${OWL_SESSION_DIR}/pending"
}

_owl_postexec() {
    local status=$?

    if [[ -z "${_OWL_ACTIVE:-}" ]]; then
        return "$status"
    fi

    if [[ -n "${OWL_SESSION_DIR:-}" && -f "${OWL_SESSION_DIR}/stop" ]]; then
        _owl_deactivate
        return "$status"
    fi

    if [[ "${_OWL_SKIP:-}" == "1" ]]; then
        _OWL_SKIP=0
        rm -f "${OWL_SESSION_DIR}/pending"
        return "$status"
    fi

    if [[ ! -f "${OWL_SESSION_DIR}/tracking.on" ]]; then
        rm -f "${OWL_SESSION_DIR}/pending"
        return "$status"
    fi

    if [[ -z "${OWL_SESSION_DIR:-}" || ! -d "${OWL_SESSION_DIR}" ]]; then
        return "$status"
    fi

    if [[ ! -f "${OWL_SESSION_DIR}/pending" ]]; then
        return "$status"
    fi
    rm -f "${OWL_SESSION_DIR}/pending"

    local cmd
    cmd="$(HISTTIMEFORMAT= history 1 | sed 's/^[[:space:]]*[0-9][0-9]*[[:space:]]*//')"

    case "${cmd,,}" in
        owl|owl\ stop|owl\ start|exit|logout|"")
            return "$status"
            ;;
    esac

    printf '%s' "$cmd" > "${OWL_SESSION_DIR}/cmd"
    printf '%s' "$PWD" > "${OWL_SESSION_DIR}/cwd"
    printf '%s' "$status" > "${OWL_SESSION_DIR}/status"

    "$(_owl_python)" "${OWL_ROOT}/src/owl_emit.py" --session "${OWL_SESSION_DIR}" \
        >/dev/null 2>>"${OWL_SESSION_DIR}/emit.err" || true

    return "$status"
}

_owl_activate() {
    if [[ -n "${_OWL_ACTIVE:-}" ]]; then
        echo "🦉 Owl is already watching this terminal. Type 'owl stop' or 'exit' to close it."
        return 0
    fi

    OWL_ROOT="$(_owl_root)"
    OWL_PYTHON="$(_owl_python)"
    export OWL_ROOT OWL_PYTHON

    OWL_SESSION_DIR="$("$OWL_PYTHON" -c "import os,sys; sys.path.insert(0, os.path.join(os.environ['OWL_ROOT'], 'src')); from paths import make_session_dir; print(make_session_dir())" 2>/dev/null || true)"
    if [[ -z "${OWL_SESSION_DIR:-}" || ! -d "${OWL_SESSION_DIR}" ]]; then
        OWL_SESSION_DIR="$(mktemp -d "${TMPDIR:-/tmp}/owl.XXXXXX")"
        chmod 700 "${OWL_SESSION_DIR}" 2>/dev/null || true
    fi
    export OWL_SESSION_DIR

    : > "${OWL_SESSION_DIR}/output.log"
    echo 0 > "${OWL_SESSION_DIR}/offset"

    "$OWL_PYTHON" "${OWL_ROOT}/main.py" \
        --session "${OWL_SESSION_DIR}" \
        --shell-pid $$ \
        >/dev/null 2>>"${OWL_SESSION_DIR}/sidecar.err" &
    echo $! > "${OWL_SESSION_DIR}/sidecar.pid"
    disown $! 2>/dev/null || true
    sleep 0.35
    if ! kill -0 "$(cat "${OWL_SESSION_DIR}/sidecar.pid")" 2>/dev/null; then
        echo "🦉 Owl window failed to open. See ${OWL_SESSION_DIR}/sidecar.err"
        if [[ -s "${OWL_SESSION_DIR}/sidecar.err" ]]; then
            tail -n 6 "${OWL_SESSION_DIR}/sidecar.err"
        fi
        unset OWL_SESSION_DIR
        return 1
    fi

    exec 3>&1 4>&2
    exec > >("$OWL_PYTHON" "${OWL_ROOT}/src/stream_capture.py" --session "${OWL_SESSION_DIR}" >&3)
    exec 2> >("$OWL_PYTHON" "${OWL_ROOT}/src/stream_capture.py" --session "${OWL_SESSION_DIR}" >&4)
    _OWL_TEE_STARTED=1

    if declare -p PROMPT_COMMAND 2>/dev/null | grep -q 'declare -a'; then
        _OWL_PROMPT_IS_ARRAY=1
        PROMPT_COMMAND=(_owl_postexec "${PROMPT_COMMAND[@]}")
    else
        _OWL_PROMPT_IS_ARRAY=0
        _OWL_OLD_PROMPT_COMMAND="${PROMPT_COMMAND-}"
        PROMPT_COMMAND="_owl_postexec${PROMPT_COMMAND:+; $PROMPT_COMMAND}"
    fi

    if [[ -n "${PS0+x}" ]]; then
        _OWL_OLD_PS0_SET=1
        _OWL_OLD_PS0="$PS0"
    else
        unset _OWL_OLD_PS0_SET
        _OWL_OLD_PS0=""
    fi
    PS0='$(_owl_preexec)'

    trap '_owl_on_shell_exit' EXIT

    _OWL_ACTIVE=1
    _OWL_SKIP=1

    echo "🦉 Owl is watching this terminal. AI replies open in a new window."
    echo "   Type 'owl stop' to close Owl and keep this shell."
    echo "   Type 'exit' to stop Owl and leave this shell."
}

if [[ "${1:-}" == "update-db" || "${1:-}" == "update-rag" || "${1:-}" == "sync-rag" ]]; then
    root="$(_owl_root)"
    addon_root="${OWL_ADDON_DIR:-$(dirname "$root")/Terminal_ai}"
    scraper="${addon_root}/src/rag_scraper.py"
    if [[ ! -f "$scraper" ]]; then
        echo "🦉 RAG scraper not found at $scraper"
        return 1
    fi
    python="$(_owl_python)"
    echo "🦉 Updating Owl RAG Vector Database..."
    "$python" "$scraper"
    return 0
fi

if [[ "${1:-}" == "stop" ]]; then
    if [[ -z "${_OWL_ACTIVE:-}" ]]; then
        echo "🦉 Owl is not running in this terminal."
        return 0
    fi
    if [[ -n "${OWL_SESSION_DIR:-}" ]]; then
        : > "${OWL_SESSION_DIR}/stop"
    fi
    _owl_deactivate
    return 0
fi

_owl_activate
