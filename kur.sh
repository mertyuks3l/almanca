#!/bin/sh
# Installs Almanca for the current user (no root). Run again to update.
# --ses also installs Piper and a German voice (about 130 MB to download).
set -eu
case "${1:-}" in
"") voice= ;;
--ses) voice=1 ;;
*)
    echo "Kullanım: ./kur.sh [--ses]" >&2
    exit 2 ;;
esac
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

# The app looks for the voice file, so that comes last: a half-finished
# installation stays silent and the next run continues it.
install_voice() {
    ses="$lib/ses"
    name=de_DE-kerstin-medium
    url=https://huggingface.co/rhasspy/piper-voices/resolve/8d2c956a41f53fda9e69322732b123196795ab29/de/de_DE/kerstin/medium
    command -v curl >/dev/null || { echo "Ses için curl gerekli; dağıtımının paketinden kur." >&2; return 1; }
    mkdir -p "$ses"
    # Also made anew when the system's Python has changed
    if ! "$ses/venv/bin/python" -c 'import sys, onnxruntime
from importlib.metadata import version
sys.exit(version("piper-tts") != "1.9.3")' 2>/dev/null; then
        echo "Piper indiriliyor…"
        /usr/bin/python3 -m venv --clear --system-site-packages "$ses/venv" || {
            echo "Debian/Ubuntu'da önce şunu kur: sudo apt install python3-venv" >&2; return 1; }
        "$ses/venv/bin/python" -m pip install --disable-pip-version-check piper-tts==1.9.3 || return 1
    fi
    fetch "$name.onnx.json" cf620f4fa16400f7e49d16b08fda3979d50f12d245870c0657e3b2e7ebf05081 &&
        fetch "$name.onnx" c56d70475fb99248a20e60dafbcd107475e60d7e01deec18ba65201d288d015d
}

# fetch <file> <sha256>: continues a broken download, keeps only what is intact
fetch() {
    if [ -e "$ses/$1" ]; then return 0; fi
    echo "$1 indiriliyor…"
    curl -fL --progress-bar -C - -o "$ses/$1.part" "$url/$1" || return 1
    if ! echo "$2  $ses/$1.part" | sha256sum -c --status; then
        rm -f "$ses/$1.part"
        echo "$1 bozuk indi." >&2
        return 1
    fi
    mv "$ses/$1.part" "$ses/$1"
}

echo "Kuruldu: $bin"
if [ "$voice" ]; then
    if ! install_voice; then
        echo "Ses kurulamadı; uygulama sessiz çalışır. Yeniden denemek için: ./kur.sh --ses" >&2
        exit 1
    fi
    command -v pw-play >/dev/null || command -v paplay >/dev/null || command -v aplay >/dev/null ||
        echo "Uyarı: sesi çalacak program yok; PipeWire, PulseAudio ya da alsa-utils kur." >&2
    echo "Ses kuruldu."
fi
if ! grep -qs 'bin/almanca' "$HOME/.config/hypr/"* && [ ! -e "$HOME/.config/autostart/$id.desktop" ]; then
    echo "Açılışta başlaması için README'deki otomatik başlatma adımına bak."
fi
