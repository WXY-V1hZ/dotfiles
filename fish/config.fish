fish_add_path --path \
    "$HOME/.nix-profile/bin" \
    "$HOME/.local/bin" \
    "$HOME/.local/share/mise/shims"

# DeepSeek API for Claude Code
set -gx ANTHROPIC_BASE_URL "https://api.deepseek.com/anthropic"
set -gx ANTHROPIC_AUTH_TOKEN "sk-95efa06fccee4bf48ce310528e3f6107"
set -gx ANTHROPIC_MODEL "deepseek-flash[1m]"
set -gx ANTHROPIC_DEFAULT_OPUS_MODEL "deepseek-flash[1m]"
set -gx ANTHROPIC_DEFAULT_SONNET_MODEL "deepseek-flash[1m]"
set -gx ANTHROPIC_DEFAULT_HAIKU_MODEL "deepseek-flash"
set -gx CLAUDE_CODE_SUBAGENT_MODEL "deepseek-flash"
set -gx CLAUDE_CODE_EFFORT_LEVEL "max"
set -gx CLAUDE_CODE_AUTO_COMPACT_WINDOW "786432"

if status is-interactive
    set -g fish_greeting ""
    /usr/bin/mise activate fish | source
    /usr/bin/starship init fish | source
    alias ls 'eza -l --icons=always'
    alias ll 'eza -lah --icons=always'
    set -l dotfiles_dir (path dirname (path dirname (realpath -- (status filename))))
    function rebuild --inherit-variable dotfiles_dir
        DOTFILES_DIR="$dotfiles_dir" nix run --impure --no-write-lock-file "$dotfiles_dir/home-manager" $argv
    end
end
