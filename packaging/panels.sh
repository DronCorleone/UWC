#!/usr/bin/env bash
# Install locally, without replacing the panel configuration or restarting Plasma.
set -euo pipefail
root="$(cd -- "$(dirname -- "$0")" && pwd -P)"
plugin=io.github.DronCorleone.uwc
target="${XDG_DATA_HOME:-$HOME/.local/share}/plasma/plasmoids/$plugin"
plasma=(qdbus6 org.kde.plasmashell /PlasmaShell)
if [[ "$("${plasma[@]}" org.kde.PlasmaShell.immutable)" != false ]]; then
    echo "Панели Plasma заблокированы" >&2
    exit 1
fi
package=(kpackagetool6 -t Plasma/Applet)
if [[ "${1:-}" == --remove ]]; then
    "${plasma[@]}" org.kde.PlasmaShell.evaluateScript "const removeUwc=true; $(cat "$root/panels.js")"
    if [[ -d "$target" ]]; then
        "${package[@]}" -r "$plugin"
    fi
    exit 0
fi
if [[ ! -d "$target" ]]; then
    "${package[@]}" -i "$root/plasma"
elif ! diff -qr "$root/plasma" "$target" >/dev/null; then
    "${package[@]}" -u "$root/plasma"
fi
"${plasma[@]}" org.kde.PlasmaShell.evaluateScript "const removeUwc=false; $(cat "$root/panels.js")"
