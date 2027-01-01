#!/bin/sh
# Installs Almanca for the current user (no root). Run again to update.
set -eu
cd "$(dirname "$0")"
id=com.mert_yuksel.Almanca
lib="$HOME/.local/lib/almanca"
bin="$HOME/.local/bin/almanca"
apps="$HOME/.local/share/applications"
icons="$HOME/.local/share/icons/hicolor/scalable/apps"

if ! /usr/bin/python3 - <<'PY'
import sys
try:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw
except (ImportError, ValueError):
    sys.exit(1)
sys.exit((Adw.MAJOR_VERSION, Adw.MINOR_VERSION) < (1, 7))
PY
then
    echo "Eksik paket var. Şunu çalıştırıp yeniden dene:" >&2
    echo "  sudo pacman -S --needed python python-gobject gtk4 libadwaita" >&2
    exit 1
fi

mkdir -p "$lib" "$(dirname "$bin")" "$apps" "$icons"
rm -rf "$lib/almanca"
cp -r almanca "$lib/almanca"
find "$lib" -name __pycache__ -type d -prune -exec rm -rf {} +

cat >"$bin" <<'SH'
#!/bin/sh
# -P: a folder named "almanca" in the current directory must not get in the way
PYTHONPATH="$HOME/.local/lib/almanca" exec /usr/bin/python3 -P -m almanca "$@"
SH
chmod +x "$bin"

sed "s|@LAUNCHER@|$bin|" "data/$id.desktop" >"$apps/$id.desktop"
cp "data/$id.svg" "$icons/"
if command -v update-desktop-database >/dev/null; then update-desktop-database -q "$apps" || true; fi

# Keeps the saved time; 19:00 the first time
"$bin" --hatirlatma

echo "Kuruldu: $bin"
if ! grep -qs 'bin/almanca' "$HOME/.config/hypr/"*; then
    echo "Açılışta başlaması için README'deki autostart satırını ekle."
fi
