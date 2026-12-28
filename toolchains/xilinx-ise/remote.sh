# Shared by the build_*_remote.sh scripts: configuration, file transfer and remote build.
# Sourced, not executed. Needs OUT (results) and S (folder of sources to send).

ise_config() {
    cfg="$(dirname "$0")/local.env"
    # Variables of the environment win over the file.
    for v in ISE_HOST ISE_KEY ISE_DIR ISE_LICENSE ISE_SETTINGS; do eval "env_$v=\${$v:-}"; done
    [ -f "$cfg" ] && . "$cfg"
    for v in ISE_HOST ISE_KEY ISE_DIR ISE_LICENSE ISE_SETTINGS; do
        eval "[ -n \"\$env_$v\" ] && $v=\$env_$v || :"
    done
    : "${ISE_HOST:?set ISE_HOST (user@host), see toolchains/xilinx-ise/local.env.example}"
    ISE_DIR="${ISE_DIR:-$1}"
    # ServerAlive: give up within a minute when the build computer restarts, instead of waiting for ever.
    SSH_OPTS="-o BatchMode=yes -o ConnectTimeout=8 -o ServerAliveInterval=15 -o ServerAliveCountMax=4"
    [ -z "${ISE_KEY:-}" ] || SSH_OPTS="-i $ISE_KEY -o IdentitiesOnly=yes $SSH_OPTS"
}

# ise_build <result files...>: send $S, run build.bat, bring back the files that exist.
ise_build() {
    remote=$(printf '%s' "$ISE_DIR" | tr '\\' '/')
    set_vars=""
    [ -z "${ISE_LICENSE:-}" ] || set_vars="set \"XILINXD_LICENSE_FILE=$ISE_LICENSE\"&& "
    [ -z "${ISE_SETTINGS:-}" ] || set_vars="${set_vars}set \"ISE_SETTINGS=$ISE_SETTINGS\"&& "
    ssh $SSH_OPTS "$ISE_HOST" "if exist \"$ISE_DIR\" rmdir /s /q \"$ISE_DIR\"" >/dev/null 2>&1 || true
    ssh $SSH_OPTS "$ISE_HOST" "mkdir \"$ISE_DIR\""
    scp -q $SSH_OPTS "$S"/* "$ISE_HOST:$remote/"
    ssh $SSH_OPTS "$ISE_HOST" "${set_vars}\"$ISE_DIR\\build.bat\" \"$ISE_DIR\"" | tee "$OUT"/build.txt
    for f in "$@"; do scp -q $SSH_OPTS "$ISE_HOST:$remote/$f" "$OUT"/ 2>/dev/null || true; done
    grep -q BUILD_OK "$OUT"/build.txt
}
