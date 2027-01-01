#!/bin/sh
# Installs Almanca for the current user (no root). Run again to update.
set -eu
cd "$(dirname "$0")"
id=com.mert_yuksel.Almanca
lib="$HOME/.local/lib/almanca"
bin="$HOME/.local/bin/almanca"
apps="$HOME/.local/share/applications"
icons="$HOME/.local/share/icons/hicolor/scalable/apps"

# Says what is wrong: a missing package and an old one need different advice
if ! problem=$(/usr/bin/python3 - 2>/dev/null <<'PY'
import sys
if sys.version_info < (3, 11):
    sys.exit(print("eski Python %d.%d 3.11" % sys.version_info[:2]) or 1)
try:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk
except (ImportError, ValueError):
    sys.exit(print("eksik") or 1)
if (Adw.MAJOR_VERSION, Adw.MINOR_VERSION) < (1, 7):
    sys.exit(print("eski libadwaita %d.%d 1.7" % (Adw.MAJOR_VERSION, Adw.MINOR_VERSION)) or 1)
PY
)
then
    case "$problem" in
    eski*)
        set -- $problem
        echo "$2 sürümün eski: $3 kurulu, en az $4 gerekli." >&2
        echo "Paketi yeniden kurmak yetmez; dağıtımının daha yeni bir sürümü gerekir" >&2
        echo "(ör. Debian 13, Ubuntu 26.04, Fedora 44)." >&2 ;;
    *)
        echo "Eksik paket var. Dağıtımına uyan komutu çalıştırıp yeniden dene:" >&2
        echo "  Arch:          sudo pacman -S --needed python python-gobject gtk4 libadwaita" >&2
        echo "  Fedora:        sudo dnf install python3-gobject gtk4 libadwaita" >&2
        echo "  Debian/Ubuntu: sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1" >&2 ;;
    esac
    exit 1
fi

mkdir -p "$lib" "$(dirname "$bin")" "$apps" "$icons"
rm -rf "$lib/almanca"
cp -r almanca "$lib/almanca"
find "$lib/almanca" -name __pycache__ -type d -prune -exec rm -rf {} +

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
if ! "$bin" --hatirlatma; then
    echo "Uyarı: günlük bildirim bu bilgisayarda çalışmayacak (systemd kullanıcı servisi gerekir)." >&2
    echo "Dersler ve seri bundan etkilenmez." >&2
fi

echo "Kuruldu: $bin"
if ! grep -qs 'bin/almanca' "$HOME/.config/hypr/"* && [ ! -e "$HOME/.config/autostart/$id.desktop" ]; then
    echo "Açılışta başlaması için README'deki otomatik başlatma adımına bak."
fi
