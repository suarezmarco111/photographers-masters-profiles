#!/usr/bin/env python3
"""Check which Masters profiles Lightroom really has, and test how it renders them.

Lightroom's library is only ever read. This tool never writes to it, deletes from it or edits it.

  check                      compare Lightroom's stored profiles with this repository
  stage                      copy only the profiles Lightroom lacks into a new folder, ready to import
  test-copy NAME             make a uniquely named copy of a profile, so an edited version always imports
  compare ORIGINAL EXPORT    compare a Lightroom export with what its profile should produce

`compare` also needs Pillow. Lightroom's storage layout is undocumented and may change.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
import hashlib
import html
import io
from pathlib import Path
import re
import shutil
import sys
import xml.etree.ElementTree as ET

import numpy as np


def find_repo() -> Path:
    for base in (Path(__file__).resolve().parent.parent, Path.cwd()):
        if (base / "scripts" / "build_xmp.py").is_file():
            return base
    sys.exit("ERROR: run this from inside the profiles repository.")


REPO_ROOT = find_repo()
sys.path.insert(0, str(REPO_ROOT / "scripts"))
import build_xmp  # noqa: E402

# Any dash counts, so hand-made copies in a group such as "Masters - Development" are found too.
GROUP_MARK = re.compile(r"<crs:Group>.*?<rdf:li[^>]*>Masters\s*[-–—]", re.S)
TEST_GROUP = "Masters — TEST"
# Folders where Lightroom (cloud) and Lightroom Classic keep imported profiles on macOS.
LIBRARY_GLOBS = (
    "Pictures/*.lrlibrary/*/cr_settings",
    "Library/Application Support/Adobe/CameraRaw/Settings",
    "Library/Application Support/Adobe/CameraRaw/ImportedSettings",
)
# Develop sliders that must be at zero for `compare` to be meaningful.
SLIDERS = (
    "Exposure2012", "Contrast2012", "Highlights2012", "Shadows2012", "Whites2012", "Blacks2012",
    "Texture", "Clarity2012", "Dehaze", "Vibrance", "Saturation", "IncrementalTemperature",
    "IncrementalTint", "PostCropVignetteAmount", "GrainAmount", "CropAngle",
)
# Pass limits in 8-bit levels. Exports are resized and sharpened, so an exact match is not expected.
# Amounts above 100% multiply those small differences, so the limits grow with the amount.
MEDIAN_LIMIT = 3.0
P95_LIMIT = 10.0


@dataclass(frozen=True)
class Profile:
    path: Path
    uuid: str
    table: str
    name: str
    mtime: float


def read_profile(path: Path) -> Profile | None:
    """Read a Masters profile, or return None for any other file."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    if not GROUP_MARK.search(text):
        return None
    uuid = re.search(r'crs:UUID="([0-9A-F]{32})"', text)
    table = re.search(r'crs:RGBTable="([0-9A-F]{32})"', text)
    name = re.search(r"<crs:Name>.*?<rdf:li[^>]*>([^<]*)<", text, re.S)
    if not (uuid and table):
        return None
    return Profile(path, uuid[1], table[1], html.unescape(name[1]) if name else path.stem, path.stat().st_mtime)


def load_repo_profiles() -> list[Profile]:
    found = [read_profile(p) for p in sorted((REPO_ROOT / "lightroom-xmp").glob("*.xmp"))]
    return [p for p in found if p]


def library_dirs(override: Path | None) -> list[Path]:
    if override:
        dirs = [override.expanduser()]
    else:
        dirs = [d for pattern in LIBRARY_GLOBS for d in sorted(Path.home().glob(pattern))]
    dirs = [d for d in dirs if d.is_dir()]
    if not dirs:
        sys.exit("ERROR: no Lightroom profile folder found. Pass one with --library.")
    return dirs


def load_library_profiles(override: Path | None) -> list[Profile]:
    found: list[Profile] = []
    for folder in library_dirs(override):
        files = sorted(folder.rglob("*.xmp"))
        try:
            next(folder.iterdir(), None)
        except PermissionError:
            sys.exit(f"ERROR: macOS did not allow reading {folder}")
        profiles = [p for p in map(read_profile, files) if p]
        print(f"Lightroom folder: {folder} ({len(profiles)} Masters files)")
        found += profiles
    return found


def classify(repo: list[Profile], library: list[Profile]) -> dict[str, list[tuple[Profile, list[Profile]]]]:
    by_uuid = defaultdict(list)
    for p in library:
        by_uuid[p.uuid].append(p)
    out: dict[str, list[tuple[Profile, list[Profile]]]] = {"current": [], "mixed": [], "outdated": [], "missing": []}
    for want in repo:
        have = sorted(by_uuid[want.uuid], key=lambda p: p.mtime)
        tables = {p.table for p in have}
        if not have:
            status = "missing"
        elif want.table not in tables:
            status = "outdated"
        elif len(tables) > 1:
            status = "mixed"
        else:
            status = "current"
        out[status].append((want, have))
    return out


def cmd_check(args: argparse.Namespace) -> int:
    repo = load_repo_profiles()
    library = load_library_profiles(args.library)
    result = classify(repo, library)
    print(f"Repository: {len(repo)} profiles in {REPO_ROOT / 'lightroom-xmp'}\n")
    labels = {
        "current": "up to date",
        "mixed": "installed, but a different version is stored too",
        "outdated": "only a different version is installed",
        "missing": "not installed",
    }
    for status, label in labels.items():
        print(f"{len(result[status]):4d}  {label}")
        if status == "current":
            continue
        for want, have in result[status]:
            print(f"        {want.name}")
            for p in have:
                mark = "matches repo" if p.table == want.table else "different"
                print(f"          {datetime.fromtimestamp(p.mtime):%Y-%m-%d %H:%M}  {p.table[:8]}  {mark}  {p.path.name}")
    known = {p.uuid for p in repo}
    retired = build_xmp.retired_uuids()
    old = [p for p in library if p.uuid in retired - known]
    if old:
        print(f"{len(old):4d}  files from earlier revisions (they stay listed beside the v2 profiles)")
    extra = [p for p in library if p.uuid not in known | retired]
    if extra:
        print(f"{len(extra):4d}  Masters files with an ID that is not in the repository (test copies, for example)")
        for p in extra:
            print(f"        {p.name}  {p.table[:8]}")
    repeats = len(library) - len({(p.uuid, p.table) for p in library})
    print(f"{repeats:4d}  extra copies with an identical look (harmless)")
    return 0 if not (result["outdated"] or result["missing"]) else 1


def new_folder(out: Path | None, prefix: str) -> Path:
    folder = out.expanduser() if out else Path.home() / "Downloads" / f"{prefix}_{datetime.now():%Y%m%d_%H%M%S}"
    if folder.exists():
        sys.exit(f"ERROR: {folder} already exists. Choose a new folder with --out.")
    folder.mkdir(parents=True)
    return folder


def cmd_stage(args: argparse.Namespace) -> int:
    result = classify(load_repo_profiles(), load_library_profiles(args.library))
    todo = [want for want, _ in result["missing"] + result["outdated"]]
    if not todo:
        print("Nothing to import. Lightroom already has every current profile.")
        return 0
    folder = new_folder(args.out, "Masters_Import")
    for p in todo:
        shutil.copy2(p.path, folder / p.path.name)
    print(f"\n{len(todo)} profiles ready in {folder}")
    print("In Lightroom: File > Import Profiles & Presets, then select every file in that folder.")
    if result["outdated"]:
        print(f"Note: {len(result['outdated'])} replace an installed version. Lightroom keeps the old copy as well.")
    return 0


def cmd_test_copy(args: argparse.Namespace) -> int:
    wanted = args.name.lower().removesuffix(".xmp")
    profiles = load_repo_profiles()
    matches = [p for p in profiles if p.path.stem.lower() == wanted]  # an exact file name wins
    matches = matches or [p for p in profiles if wanted in f"{p.path.stem} {p.name}".lower()]
    if len(matches) != 1:
        print(f"ERROR: {args.name!r} matches {len(matches)} profiles.", file=sys.stderr)
        for p in matches:
            print(f"  {p.path.stem}", file=sys.stderr)
        return 2
    src = matches[0]
    # The ID depends on the look, so each edited version is a new profile to Lightroom.
    uuid = hashlib.md5(f"masters-profiles-test/{src.uuid}/{src.table}".encode()).hexdigest().upper()
    label = f"TEST {src.table[:4]} — {src.name}"
    text = src.path.read_text(encoding="utf-8").replace(f'crs:UUID="{src.uuid}"', f'crs:UUID="{uuid}"')
    for tag, value in (("Name", label), ("SortName", label), ("Group", TEST_GROUP)):
        pattern = rf"(<crs:{tag}>.*?<rdf:li[^>]*>)[^<]*(<)"
        text, count = re.subn(pattern, lambda m: m[1] + html.escape(value, quote=False) + m[2], text, flags=re.S)
        if count != 1:
            sys.exit(f"ERROR: expected one {tag} in {src.path.name}, found {count}")
    ET.fromstring(text)
    folder = new_folder(args.out, "Masters_Test")
    dest = folder / f"TEST_{src.table[:4]}_{src.path.name}"
    dest.write_text(text, encoding="utf-8", newline="\n")
    print(f"{dest}\nIt will appear in Lightroom as: {TEST_GROUP} > {label}")
    return 0


def load_srgb(path: Path):
    from PIL import Image, ImageCms, ImageOps

    im = Image.open(path)
    icc = im.info.get("icc_profile")
    im = ImageOps.exif_transpose(im).convert("RGB")
    if icc:
        im = ImageCms.profileToProfile(
            im, ImageCms.ImageCmsProfile(io.BytesIO(icc)), ImageCms.createProfile("sRGB"), outputMode="RGB",
            renderingIntent=1,
        )
    return im


def apply_table(table: np.ndarray, rgb: np.ndarray) -> np.ndarray:
    """Trilinear lookup of [0, 1] sRGB values in an [R, G, B] table."""
    n = table.shape[0] - 1
    q = np.clip(rgb, 0.0, 1.0) * n
    i = np.minimum(q.astype(int), n - 1)
    f = q - i
    out = np.zeros_like(rgb)
    for dr in (0, 1):
        for dg in (0, 1):
            for db in (0, 1):
                w = np.abs(1 - dr - f[..., 0]) * np.abs(1 - dg - f[..., 1]) * np.abs(1 - db - f[..., 2])
                out += w[..., None] * table[i[..., 0] + dr, i[..., 1] + dg, i[..., 2] + db]
    return out


def cmd_compare(args: argparse.Namespace) -> int:
    try:
        from PIL import Image
    except ImportError:
        sys.exit("ERROR: compare needs Pillow. Install it with: .venv/bin/python -m pip install pillow")

    packet = re.search(rb"<x:xmpmeta.*?</x:xmpmeta>", args.export.read_bytes(), re.S)
    text = packet[0].decode("utf-8", "replace") if packet else ""
    look = re.search(r"<crs:Look>.*?</crs:Look>", text, re.S)
    table_id = re.search(r'crs:RGBTable="([0-9A-F]{32})"', look[0]) if look else None
    if not table_id:
        sys.exit("ERROR: no table profile recorded in the export. Export from Lightroom with all metadata included.")
    name = re.search(r'crs:Name="([^"]*)"', look[0])
    amount = float(re.search(r'crs:Amount="([^"]*)"', look[0])[1]) if "crs:Amount=" in look[0] else 1.0

    source = next((p for p in load_repo_profiles() if p.table == table_id[1]), None)
    in_repo = source is not None
    if source is None:
        source = next((p for p in load_library_profiles(args.library) if p.table == table_id[1]), None)
    if source is None:
        sys.exit(f"ERROR: table {table_id[1][:8]} is in neither the repository nor Lightroom's folder.")
    payload = re.search(r'crs:Table_[0-9A-F]{32}="([^"]*)"', source.path.read_text(encoding="utf-8"))
    table, meta, _ = build_xmp.decode_rgb_table(html.unescape(payload[1]))
    if meta["md5"] != table_id[1]:
        sys.exit(f"ERROR: {source.path} is damaged (table fingerprint does not match).")
    limit = float(meta["max_amount"])

    print(f"Profile in export: {html.unescape(name[1]) if name else source.name}")
    print(f"Version: {table_id[1][:8]} ({'matches this repository' if in_repo else 'NOT the repository version'})")
    print(f"Amount: {amount * 100:.0f} (the profile allows up to {limit * 100:.0f})")
    outside = text.replace(look[0], "")
    moved = [s for s in SLIDERS if (m := re.search(rf'crs:{s}="([^"]*)"', outside)) and float(m[1]) != 0]
    if moved:
        print(f"WARNING: other edits are active, so the comparison is unreliable: {', '.join(moved)}")

    original, export = load_srgb(args.original), load_srgb(args.export)
    if abs(original.width / original.height / (export.width / export.height) - 1) > 0.01:
        sys.exit(f"ERROR: different shapes, {original.size} and {export.size}. Export without cropping.")
    scale = min(1.0, 640 / max(export.size))
    size = (max(1, round(export.width * scale)), max(1, round(export.height * scale)))

    def small(im) -> np.ndarray:
        return np.asarray(im.resize(size, Image.Resampling.BOX), dtype=np.float64) / 255.0

    # Apply the look at export size, then shrink both, so averaging does not hide or invent differences.
    full = np.asarray(original.resize(export.size, Image.Resampling.LANCZOS), dtype=np.float64) / 255.0
    looked = apply_table(table, full)
    actual = small(export)

    def error(at: float) -> tuple[float, float]:
        want = np.clip(full + at * (looked - full), 0.0, 1.0)
        want_small = small(Image.fromarray((want * 255 + 0.5).astype(np.uint8)))
        diff = np.abs(want_small - actual).max(axis=-1) * 255
        return float(np.median(diff)), float(np.percentile(diff, 95))

    med, p95 = error(min(amount, limit))
    print(f"Difference from the expected result (0-255 scale): median {med:.1f}, 95th percentile {p95:.1f}")
    if amount > limit:
        med_over, p95_over = error(amount)
        print(f"Difference if Lightroom ignored the limit: median {med_over:.1f}, 95th percentile {p95_over:.1f}")
        if med_over < med:
            print("RESULT: FAIL - Lightroom went past the profile's Amount limit")
            return 1
    slack = max(1.0, min(amount, limit))
    good = med <= MEDIAN_LIMIT * slack and p95 <= P95_LIMIT * slack and not moved
    print(f"RESULT: {'PASS - Lightroom rendered the profile as designed' if good else 'CHECK - the export differs from the design'}")
    return 0 if good else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--library", type=Path, help="Lightroom profile folder, if it is not found automatically")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check").set_defaults(run=cmd_check)
    p = sub.add_parser("stage")
    p.add_argument("--out", type=Path)
    p.set_defaults(run=cmd_stage)
    p = sub.add_parser("test-copy")
    p.add_argument("name", help="part of the profile's name, such as Solarization")
    p.add_argument("--out", type=Path)
    p.set_defaults(run=cmd_test_copy)
    p = sub.add_parser("compare")
    p.add_argument("original", type=Path)
    p.add_argument("export", type=Path)
    p.set_defaults(run=cmd_compare)
    args = parser.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    raise SystemExit(main())
