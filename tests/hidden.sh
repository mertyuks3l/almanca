#!/bin/sh
# Runs the interface test inside KWin's virtual display: nothing appears on screen.
# Usage: tests/hidden.sh <folder for the pictures> [--dark] [--serbest] [--seviye=A2]
set -eu
if [ "${1:-}" = --inside ]; then
    cd "$ALMANCA_REPO"
    unset XDG_CONFIG_HOME XDG_CACHE_HOME
    export WAYLAND_DISPLAY="$ALMANCA_SOCKET" GDK_BACKEND=wayland GTK_A11Y=none
    status=0
    timeout 100 python3 -m tests.ui_run "$ALMANCA_SHOTS" $ALMANCA_ARGS >"$ALMANCA_TMP/log" 2>&1 || status=$?
    echo "$status" >"$ALMANCA_TMP/status"
    exit 0
fi
ALMANCA_REPO=$(cd "$(dirname "$0")/.." && pwd)
ALMANCA_SHOTS=$(realpath -m "$1")
shift
ALMANCA_ARGS="$*"
ALMANCA_TMP=$(mktemp -d)
ALMANCA_SOCKET=almanca-test-$$
export ALMANCA_SOCKET ALMANCA_REPO ALMANCA_SHOTS ALMANCA_ARGS ALMANCA_TMP
trap 'rm -rf "$ALMANCA_TMP"' EXIT
cat >"$ALMANCA_TMP/run" <<EOF
#!/bin/sh
exec "$ALMANCA_REPO/tests/hidden.sh" --inside
EOF
chmod +x "$ALMANCA_TMP/run"
# Own D-Bus and config folder, so the running desktop isn't touched
XDG_CONFIG_HOME="$ALMANCA_TMP/config" XDG_CACHE_HOME="$ALMANCA_TMP/cache" QT_QPA_PLATFORM='' \
    timeout 120 dbus-run-session -- kwin_wayland --virtual --width 1280 --height 900 \
    --socket "$ALMANCA_SOCKET" --no-lockscreen --no-global-shortcuts \
    --exit-with-session "$ALMANCA_TMP/run" >"$ALMANCA_TMP/kwin" 2>&1 || true
cat "$ALMANCA_TMP/log"
exit "$(cat "$ALMANCA_TMP/status")"
