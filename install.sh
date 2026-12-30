#!/usr/bin/env bash
set -euo pipefail

repo_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
config_dir="${XDG_CONFIG_HOME:-$HOME/.config}"
data_dir="$HOME/.local/share"
backup_dir=""
link_config() {
    local source="$1" destination="$2" relative
    mkdir -p -- "$(dirname -- "$destination")"
    if [[ -L "$destination" && "$(readlink -- "$destination")" == "$source" ]]; then
        printf 'Already linked: %s\n' "$destination"
        return
    fi
    if [[ -e "$destination" || -L "$destination" ]]; then
        if [[ -z "$backup_dir" ]]; then
            backup_dir="$HOME/.dotfiles-backup/$(date +%Y%m%d-%H%M%S)-$$"
            mkdir -p -- "$backup_dir"
        fi
        relative="${destination#"$HOME"/}"
        if [[ "$relative" == "$destination" ]]; then
            relative="external/${destination#/}"
        fi
        mkdir -p -- "$backup_dir/$(dirname -- "$relative")"
        mv -- "$destination" "$backup_dir/$relative"
    fi
    ln -s -- "$source" "$destination"
    printf 'Linked: %s\n' "$destination"
}
link_config "$repo_dir/.config/niri" "$config_dir/niri"
link_config "$repo_dir/.config/noctalia" "$config_dir/noctalia"
link_config "$repo_dir/ajazz" "$data_dir/dotfiles-ajazz"
link_config "$repo_dir/.config/noctalia/plugins/ajazz-battery" "$data_dir/noctalia/plugins/ajazz-battery"
for app in easyeffects fastfetch ghostty; do
    link_config "$repo_dir/.config/$app" "$config_dir/$app"
done
for image in "$repo_dir"/wallpapers/*.png; do
    link_config "$image" "$HOME/Изображения/$(basename -- "$image")"
done
if [[ -n "$backup_dir" ]]; then
    printf 'Backup: %s\n' "$backup_dir"
fi
printf 'Done. Install niri, Noctalia and the applications used in keybinds if needed.\n'
