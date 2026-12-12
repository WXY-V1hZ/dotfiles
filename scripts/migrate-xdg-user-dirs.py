#!/usr/bin/python3
"""Migrate Fedora XDG directories and update their KDE Places shortcuts."""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import unquote, urlsplit, urlunsplit
from xml.dom import minidom


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Preview changes (default).")
    mode.add_argument("--apply", action="store_true", help="Apply changes to the current user's home.")
    options = parser.parse_args()
    if os.geteuid() == 0:
        parser.error("Run this script as your regular user, without sudo.")

    home = Path.home()
    config_dir = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
    config = config_dir / "user-dirs.dirs"
    data_dir = Path(os.environ.get("XDG_DATA_HOME") or home / ".local/share")
    places = data_dir / "user-places.xbel"
    renamed_dirs = {
        "DESKTOP": ("桌面", "Desktop"),
        "DOWNLOAD": ("下载", "Downloads"),
        "DOCUMENTS": ("文档", "Documents"),
        "PICTURES": ("图片", "Pictures"),
        "PROJECTS": ("项目", "Projects"),
    }
    disabled_dirs = {
        "PUBLICSHARE": "公共",
        "TEMPLATES": "模板",
        "VIDEOS": "视频",
        "MUSIC": "音乐",
    }

    moves = []
    creates = []
    removals = []
    for old_name, new_name in renamed_dirs.values():
        old_dir, new_dir = home / old_name, home / new_name
        if os.path.lexists(old_dir):
            if old_dir.is_symlink() or not old_dir.is_dir():
                sys.exit(f"Cannot safely rename {old_dir} to {new_dir}")
            if not os.path.lexists(new_dir):
                moves.append((old_dir, new_dir))
                continue
            if new_dir.is_symlink() or not new_dir.is_dir():
                sys.exit(f"Expected a real directory at {new_dir}")
            for entry in sorted(old_dir.iterdir()):
                target = new_dir / entry.name
                if os.path.lexists(target):
                    sys.exit(f"Cannot merge {entry}: {target} already exists")
                moves.append((entry, target))
            removals.append(old_dir)
        elif not new_dir.is_dir():
            if os.path.lexists(new_dir):
                sys.exit(f"Expected a directory at {new_dir}")
            creates.append(new_dir)

    for name in disabled_dirs.values():
        directory = home / name
        if os.path.lexists(directory):
            if directory.is_symlink() or not directory.is_dir() or any(directory.iterdir()):
                sys.exit(f"Refusing to remove a path that is not an empty directory: {directory}")
            removals.append(directory)

    if config.is_symlink() or (config.exists() and not config.is_file()):
        sys.exit(f"Expected a regular file at {config}")
    original = config.read_text(encoding="utf-8") if config.exists() else ""
    updated = original
    settings = {key: f"$HOME/{name}" for key, (_, name) in renamed_dirs.items()}
    settings.update(dict.fromkeys(disabled_dirs, "$HOME/"))
    for key, value in settings.items():
        variable = f"XDG_{key}_DIR"
        line = f'{variable}="{value}"'
        updated, count = re.subn(rf"^{variable}=.*$", line, updated, flags=re.MULTILINE)
        if count == 0:
            if updated and not updated.endswith("\n"):
                updated += "\n"
            updated += line + "\n"

    def update_places(original_places):
        document = minidom.parseString(original_places)
        if document.documentElement.tagName != "xbel":
            sys.exit(f"Expected an XBEL document at {places}")
        renamed_paths = {home / old: home / new for old, new in renamed_dirs.values()}
        disabled_paths = {home / name for name in disabled_dirs.values()}
        changed = False
        for bookmark in document.getElementsByTagName("bookmark"):
            url = urlsplit(bookmark.getAttribute("href"))
            if url.scheme != "file" or url.netloc not in ("", "localhost"):
                continue
            path = Path(unquote(url.path))
            if path in disabled_paths:
                bookmark.parentNode.removeChild(bookmark)
                changed = True
                continue
            for source, target in renamed_paths.items():
                if path.is_relative_to(source):
                    destination = target / path.relative_to(source)
                    destination_url = urlsplit(destination.as_uri())
                    bookmark.setAttribute("href", urlunsplit(url._replace(path=destination_url.path)))
                    changed = True
                    break
        return document.toxml(encoding="UTF-8").decode("utf-8") + "\n" if changed else original_places

    original_places = updated_places = None
    if os.path.lexists(places):
        if places.is_symlink() or not places.is_file():
            sys.exit(f"Expected a regular file at {places}")
        original_places = places.read_text(encoding="utf-8")
        updated_places = update_places(original_places)

    def write_config(path, contents):
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as temporary:
            temporary_path = Path(temporary.name)
            try:
                temporary.write(contents)
                temporary.flush()
                if path.exists():
                    shutil.copymode(path, temporary_path)
                temporary_path.replace(path)
            finally:
                temporary_path.unlink(missing_ok=True)

    for old_dir, new_dir in moves:
        print(f"Move {old_dir} to {new_dir}")
    for directory in creates:
        print(f"Create {directory}")
    if updated != original:
        print(f"Update {config}")
    if updated_places != original_places:
        print(f"Update KDE Places in {places}")
    for directory in removals:
        print(f"Remove empty directory {directory}")
    if not (moves or creates or removals or updated != original or updated_places != original_places):
        print("No changes needed.")
        return
    if not options.apply:
        return

    for old_dir, new_dir in moves:
        subprocess.run(["mv", "-T", "--update=none-fail", "--", old_dir, new_dir], check=True)
    for directory in creates:
        directory.mkdir(exist_ok=True)
    if updated != original:
        write_config(config, updated)
    if updated_places != original_places:
        if places.read_text(encoding="utf-8") != original_places:
            sys.exit(f"KDE Places changed during migration: {places}")
        write_config(places, updated_places)
    for directory in removals:
        directory.rmdir()


if __name__ == "__main__":
    main()
