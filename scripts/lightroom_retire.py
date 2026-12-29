#!/usr/bin/env python3
"""Move old Masters profiles out of Lightroom's library into a backup folder, with undo.

  list                 show what would move; changes nothing
  move                 move every old version whose replacement is installed
  move --name TEXT     move only the profiles whose Lightroom name contains TEXT
  undo FOLDER          put everything from a backup folder back

Nothing is deleted. Lightroom must be closed for move and undo. Run from the profiles repository.
"""

from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import sys

for base in (Path(__file__).resolve().parent.parent, Path.cwd()):
    if (base / "scripts" / "lightroom_check.py").is_file():
        sys.path.insert(0, str(base / "scripts"))
        break
else:
    sys.exit("ERROR: run this from inside the profiles repository, on an up-to-date main.")

import build_xmp  # noqa: E402
import lightroom_check as check  # noqa: E402

MANIFEST = "manifest.json"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require_lightroom_closed() -> None:
    try:
        running = subprocess.run(["ps", "-axo", "comm="], capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        sys.exit("ERROR: could not check whether Lightroom is running. Nothing was changed.")
    # Match the app itself, not helper processes that keep running after it quits.
    names = {line.strip().rsplit("/", 1)[-1] for line in running.splitlines()}
    if names & {"Adobe Lightroom", "Adobe Lightroom CC", "Adobe Lightroom Classic"}:
        sys.exit("Lightroom is open. Quit it (Command-Q) and run this again. Nothing was changed.")


def select(library: list[check.Profile], name: str | None) -> list[check.Profile]:
    repo = check.load_repo_profiles()
    current = {p.uuid for p in repo}
    if name:
        # A named profile must not be one of the current ones.
        return [p for p in library if name.lower() in p.name.lower() and p.uuid not in current]
    installed = {(p.uuid, p.table) for p in library}
    ready = {p.uuid for p in repo if (p.uuid, p.table) in installed}
    chosen = []
    for spec in build_xmp.build_lut.PROFILE_SPECS:
        if build_xmp.deterministic_uuid_for_spec(spec) not in ready:
            continue  # keep the old version until its replacement is installed
        old = {
            build_xmp.deterministic_uuid_for_spec(spec, r) for r in range(1, build_xmp.revision_for_spec(spec))
        }
        chosen += [p for p in library if p.uuid in old]
    return chosen


def show(chosen: list[check.Profile]) -> None:
    for name in sorted({p.name for p in chosen}):
        print(f"  {name}  ({sum(p.name == name for p in chosen)} files)")


def cmd_move(args: argparse.Namespace) -> int:
    chosen = select(check.load_library_profiles(args.library), args.name)
    if not chosen:
        print("Nothing to move.")
        return 0
    print(f"\n{len(chosen)} old files:")
    show(chosen)
    if args.command == "list":
        print("\nThis was only a preview. Nothing was changed.")
        return 0
    require_lightroom_closed()
    folder = Path.home() / "Documents" / f"Masters_Retired_{datetime.now():%Y%m%d_%H%M%S}"
    folder.mkdir(parents=True)
    entries = [{"from": str(p.path), "file": p.path.name, "name": p.name, "sha256": digest(p.path)} for p in chosen]
    if len({e["file"] for e in entries}) != len(entries):
        sys.exit("ERROR: two files share a name. Nothing was changed.")
    (folder / MANIFEST).write_text(json.dumps(entries, indent=2, ensure_ascii=False), encoding="utf-8")
    # Copy and check everything first, so a failure cannot leave a file without a backup.
    for p, e in zip(chosen, entries):
        (folder / e["file"]).write_bytes(p.path.read_bytes())
        if digest(folder / e["file"]) != e["sha256"]:
            sys.exit(f"ERROR: backup of {p.path.name} does not match. Nothing was moved.")
    for p in chosen:
        p.path.unlink()
    print(f"\nMoved {len(chosen)} files to {folder}\nTo undo, quit Lightroom and run this script with: undo {folder}")
    return 0


def cmd_undo(args: argparse.Namespace) -> int:
    require_lightroom_closed()
    folder = args.folder.expanduser()
    entries = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
    restored = 0
    for e in entries:
        source, target = folder / e["file"], Path(e["from"])
        if digest(source) != e["sha256"]:
            sys.exit(f"ERROR: {source} has changed. Stopped after {restored} files.")
        if target.exists():
            print(f"  already there, skipped: {target.name}")
            continue
        target.write_bytes(source.read_bytes())
        restored += 1
    print(f"Put back {restored} files. The backup folder was kept.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--library", type=Path)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("list", "move"):
        p = sub.add_parser(name)
        p.add_argument("--name")
        p.set_defaults(run=cmd_move)
    p = sub.add_parser("undo")
    p.add_argument("folder", type=Path)
    p.set_defaults(run=cmd_undo)
    args = parser.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    raise SystemExit(main())
