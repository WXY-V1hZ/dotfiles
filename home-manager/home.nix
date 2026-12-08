{ config, lib, pkgs, ... }:

let
  checkout = builtins.getEnv "DOTFILES_DIR";
  dotfiles = if checkout == "" then "${config.home.homeDirectory}/dotfiles" else checkout;
  fontDirectory = "${dotfiles}/fonts";
  hasFonts = builtins.pathExists fontDirectory;
  configFiles = [
    "fish/config.fish"
    "git/config"
    "starship.toml"
    "Code/User/settings.json"
    "ghostty/config.ghostty"
    "kanata/kanata.kbd"
  ]
  ++ map (theme: "ghostty/themes/${theme}") (builtins.attrNames (builtins.readDir ../ghostty/themes));
in
{
  home.username = builtins.getEnv "USER";
  home.homeDirectory = builtins.getEnv "HOME";
  home.stateVersion = "26.05";

  assertions = [
    {
      assertion = config.home.username != "" && lib.hasPrefix "/" config.home.homeDirectory;
      message = "Run Home Manager as the target user with USER and HOME set, using --impure.";
    }
    {
      assertion = lib.hasPrefix "/" dotfiles;
      message = "DOTFILES_DIR must be the absolute path to the dotfiles checkout.";
    }
  ];

  xdg.enable = true;
  fonts.fontconfig.enable = true;
  targets.genericLinux.enable = true;

  programs.home-manager.enable = true;
  news.display = "silent";

  home.packages = [ pkgs.kanata ];

  xdg.dataFile.fonts = lib.mkIf hasFonts {
    source = config.lib.file.mkOutOfStoreSymlink fontDirectory;
  };

  home.activation.refreshFontCache = lib.mkIf hasFonts (lib.hm.dag.entryAfter [ "linkGeneration" ] ''
    run ${lib.getExe' pkgs.fontconfig "fc-cache"} -f ${lib.escapeShellArg "${config.xdg.dataHome}/fonts"}
  '');

  xdg.configFile = lib.genAttrs configFiles (file: {
    source = config.lib.file.mkOutOfStoreSymlink "${dotfiles}/${file}";
    force = true;
  });

  home.activation.checkDotfiles = lib.hm.dag.entryBefore [ "writeBoundary" ] ''
    for file in ${lib.escapeShellArgs configFiles}; do
      source=${lib.escapeShellArg dotfiles}/"$file"
      target=${lib.escapeShellArg config.xdg.configHome}/"$file"
      if [[ ! -f "$source" ]]; then
        errorEcho "Missing dotfiles source: $source"
        exit 1
      fi
      if [[ "$(realpath -m -- "''${target%/*}")" == "$(realpath -e -- "''${source%/*}")" ]] ||
         [[ ! -L "$target" && ( -e "$target" && ! -f "$target" || "$target" -ef "$source" ) ]]; then
        errorEcho "Cannot replace $target with a link to $source"
        exit 1
      fi
    done
  '';

  # Home Manager's legacy linker leaves identical regular files in place.
  home.activation.replaceDotfiles = lib.hm.dag.entryBetween [ "linkGeneration" ] [ "writeBoundary" ] ''
    for file in ${lib.escapeShellArgs (map (file: config.xdg.configFile.${file}.target) configFiles)}; do
      target="$HOME/$file"
      if [[ -f "$target" && ! -L "$target" ]]; then
        run ln -Tsf -- "${config.home-files}/$file" "$target"
        echo "Replaced existing application configuration: $target"
      fi
    done
  '';

  systemd.user.services.kanata = {
    Unit = {
      Description = "Kanata keyboard remapper";
      StartLimitIntervalSec = 60;
      StartLimitBurst = 5;
      X-Restart-Triggers = [ (builtins.hashFile "sha256" ../kanata/kanata.kbd) ];
    };

    Service = {
      ExecStart = lib.hm.strings.escapeSystemdExecArgs [
        (lib.getExe pkgs.kanata)
        "--cfg"
        "${dotfiles}/kanata/kanata.kbd"
        "--no-wait"
      ];
      Restart = "on-failure";
      RestartSec = 3;
    };

    Install.WantedBy = [ "default.target" ];
  };
}
