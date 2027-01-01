#!/bin/sh
# Removes Almanca. Word lists and progress stay unless --hepsi is given.
set -eu
id=com.mert_yuksel.Almanca
data="${XDG_DATA_HOME:-$HOME/.local/share}/almanca"
units="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"

systemctl --user disable --now almanca-hatirlat.timer 2>/dev/null || true
systemctl --user stop almanca-hatirlat.service 2>/dev/null || true
systemctl --user clean --what=state almanca-hatirlat.timer 2>/dev/null || true
rm -f "$units/almanca-hatirlat.timer" "$units/almanca-hatirlat.service"
systemctl --user daemon-reload 2>/dev/null || true

rm -rf "$HOME/.local/lib/almanca" "${XDG_CACHE_HOME:-$HOME/.cache}/almanca"
rm -f "$HOME/.local/bin/almanca" \
      "$HOME/.local/share/applications/$id.desktop" \
      "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/$id.desktop" \
      "$HOME/.local/share/icons/hicolor/scalable/apps/$id.svg"
echo "Almanca kaldırıldı."

if [ "${1:-}" = --hepsi ]; then
    printf '%s silinecek (kelime listelerin, ilerlemen ve varsa kendi ses dosyaların). Geri alınamaz. Emin misin? [e/H] ' "$data"
    read -r answer
    if [ "$answer" = e ] || [ "$answer" = E ]; then
        rm -rf "$data"
        echo "Veriler de silindi."
    else
        echo "Veriler duruyor: $data"
    fi
else
    echo "Kelime listelerin ve ilerlemen duruyor: $data"
fi

if grep -qs 'bin/almanca' "$HOME/.config/hypr/"*; then
    echo "Hyprland autostart satırını da sil:"
    grep -n 'bin/almanca' "$HOME/.config/hypr/"*
fi
