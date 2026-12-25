#!/usr/bin/env python3
"""Build and verify compact 33-point LUT PNG strips (1089x33) and catalog metadata for docs/.

- Zero external dependencies beyond numpy (uses Python stdlib zlib/struct PNG codec).
- Reads profile math directly from scripts/build_lut.py without modifying it.
- Packing layout (N = 33, width = 1089, height = 33):
    pixel(x = b * 33 + r, y = g) = RGB output for lattice node (r, g, b) in [0..32].
- Verification measures trilinear interpolation error of every 33-point 8-bit PNG strip
  against its 65-point float64 reference LUT on samples/filter_test_chart.png.
"""

from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
DOCS_DIR = REPO_ROOT / "docs"
WEB_LUTS_DIR = DOCS_DIR / "luts"
PROFILES_JSON = DOCS_DIR / "profiles.json"
SAMPLE_JPG = DOCS_DIR / "sample.jpg"
INDEX_MD = REPO_ROOT / "INDEX.md"
FILTER_CHART_PNG = REPO_ROOT / "samples" / "filter_test_chart.png"
WEB_LUT_SIZE = 33
MAX_ALLOWED_ERR = 0.02  # ~5.1 / 255 ceiling (actual typical max error is much smaller)

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import build_lut  # noqa: E402


# ---------------------------------------------------------------------------
# Minimal, standards-compliant 8-bit RGB/RGBA PNG encoder & decoder (stdlib)
# ---------------------------------------------------------------------------

def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def write_png_rgb(path: Path, img_u8: np.ndarray) -> None:
    """Write an (H, W, 3) uint8 array as a lossless 8-bit RGB PNG using Sub filtering."""
    if img_u8.ndim != 3 or img_u8.shape[2] != 3 or img_u8.dtype != np.uint8:
        raise ValueError(f"Expected (H, W, 3) uint8 image, got {img_u8.shape} {img_u8.dtype}")
    h, w, _ = img_u8.shape
    raw_rows = bytearray()
    # Filter type 1 (Sub): predicts each byte from the byte 3 positions to its left.
    for y in range(h):
        row = img_u8[y].reshape(-1)
        prev = np.empty_like(row)
        prev[:3] = 0
        prev[3:] = row[:-3]
        filtered = ((row.astype(np.int16) - prev.astype(np.int16)) & 0xFF).astype(np.uint8)
        raw_rows.append(1)
        raw_rows.extend(filtered.tobytes())

    compressed = zlib.compress(bytes(raw_rows), level=9)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)  # 8-bit truecolor RGB
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", compressed)
        + _png_chunk(b"IEND", b"")
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png_bytes)


def _paeth(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> np.ndarray:
    p = a + b - c
    pa = np.abs(p - a)
    pb = np.abs(p - b)
    pc = np.abs(p - c)
    return np.where((pa <= pb) & (pa <= pc), a, np.where(pb <= pc, b, c))


def read_png_rgb(path: Path) -> np.ndarray:
    """Read a non-interlaced 8-bit RGB or RGBA PNG into an (H, W, 3) uint8 array."""
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"Not a PNG file: {path}")

    pos = 8
    width = height = bit_depth = color_type = interlace = None
    idat_parts: list[bytes] = []
    while pos < len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        tag = data[pos + 4 : pos + 8]
        chunk_data = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if tag == b"IHDR":
            width, height, bit_depth, color_type, _, _, interlace = struct.unpack(">IIBBBBB", chunk_data)
        elif tag == b"IDAT":
            idat_parts.append(chunk_data)
        elif tag == b"IEND":
            break

    if width is None or height is None:
        raise ValueError(f"Missing IHDR in {path}")
    if bit_depth != 8 or color_type not in (2, 6) or interlace != 0:
        raise ValueError(
            f"Unsupported PNG format in {path}: bit_depth={bit_depth}, color_type={color_type}, interlace={interlace}"
        )

    bpp = 3 if color_type == 2 else 4
    stride = width * bpp
    raw = zlib.decompress(b"".join(idat_parts))
    expected_len = height * (stride + 1)
    if len(raw) != expected_len:
        raise ValueError(f"Unexpected decompressed PNG size in {path}: {len(raw)} vs {expected_len}")

    out = np.zeros((height, stride), dtype=np.uint8)
    for y in range(height):
        offset = y * (stride + 1)
        ftype = raw[offset]
        scan = np.frombuffer(raw, dtype=np.uint8, count=stride, offset=offset + 1).astype(np.int16)
        up = out[y - 1].astype(np.int16) if y > 0 else np.zeros(stride, dtype=np.int16)
        if ftype == 0:
            recon = scan
        elif ftype == 1:
            recon = np.empty(stride, dtype=np.int16)
            for i in range(stride):
                left = recon[i - bpp] if i >= bpp else 0
                recon[i] = (scan[i] + left) & 0xFF
        elif ftype == 2:
            recon = (scan + up) & 0xFF
        elif ftype == 3:
            recon = np.empty(stride, dtype=np.int16)
            for i in range(stride):
                left = recon[i - bpp] if i >= bpp else 0
                recon[i] = (scan[i] + ((left + up[i]) >> 1)) & 0xFF
        elif ftype == 4:
            recon = np.empty(stride, dtype=np.int16)
            for i in range(stride):
                a = recon[i - bpp] if i >= bpp else 0
                b = up[i]
                c = up[i - bpp] if i >= bpp else 0
                recon[i] = (scan[i] + int(_paeth(a, b, c))) & 0xFF
        else:
            raise ValueError(f"Unknown PNG filter type {ftype} in {path}")
        out[y] = recon.astype(np.uint8)

    img = out.reshape(height, width, bpp)
    return img[:, :, :3].copy()


# ---------------------------------------------------------------------------
# 33-point PNG packing / unpacking & exact 3D trilinear interpolation
# ---------------------------------------------------------------------------

def pack_lut33_strip(lut33: np.ndarray) -> np.ndarray:
    """Pack (33, 33, 33, 3) float64 [B, G, R, C] LUT into (33, 1089, 3) uint8 strip."""
    n = WEB_LUT_SIZE
    if lut33.shape != (n, n, n, 3):
        raise ValueError(f"Expected ({n}, {n}, {n}, 3), got {lut33.shape}")
    u8 = np.round(np.clip(lut33, 0.0, 1.0) * 255.0).astype(np.uint8)
    # Transpose (B, G, R, C) -> (G, B, R, C) -> reshape (G, B*R, C) so pixel(x=b*N+r, y=g) = lut[b,g,r]
    return u8.transpose(1, 0, 2, 3).reshape(n, n * n, 3)


def unpack_lut33_strip(strip_u8: np.ndarray) -> np.ndarray:
    """Unpack (33, 1089, 3) uint8 strip back to (33, 33, 33, 3) float64 [B, G, R, C] in [0, 1]."""
    n = WEB_LUT_SIZE
    if strip_u8.shape != (n, n * n, 3):
        raise ValueError(f"Expected ({n}, {n * n}, 3), got {strip_u8.shape}")
    return strip_u8.reshape(n, n, n, 3).transpose(1, 0, 2, 3).astype(np.float64) / 255.0


def apply_lut_trilinear(img_f64: np.ndarray, lut: np.ndarray) -> np.ndarray:
    """Apply a (N, N, N, 3) [B, G, R, C] 3D LUT to an (..., 3) float64 image using trilinear interpolation."""
    n = lut.shape[0]
    scale = float(n - 1)
    rgb = np.clip(img_f64, 0.0, 1.0)
    r = rgb[..., 0] * scale
    g = rgb[..., 1] * scale
    b = rgb[..., 2] * scale

    r0 = np.floor(r).astype(np.int32)
    g0 = np.floor(g).astype(np.int32)
    b0 = np.floor(b).astype(np.int32)
    r1 = np.minimum(r0 + 1, n - 1)
    g1 = np.minimum(g0 + 1, n - 1)
    b1 = np.minimum(b0 + 1, n - 1)

    fr = (r - r0)[..., np.newaxis]
    fg = (g - g0)[..., np.newaxis]
    fb = (b - b0)[..., np.newaxis]

    c000 = lut[b0, g0, r0]
    c001 = lut[b0, g0, r1]
    c010 = lut[b0, g1, r0]
    c011 = lut[b0, g1, r1]
    c100 = lut[b1, g0, r0]
    c101 = lut[b1, g0, r1]
    c110 = lut[b1, g1, r0]
    c111 = lut[b1, g1, r1]

    c00 = c000 * (1.0 - fr) + c001 * fr
    c01 = c010 * (1.0 - fr) + c011 * fr
    c10 = c100 * (1.0 - fr) + c101 * fr
    c11 = c110 * (1.0 - fr) + c111 * fr

    c0 = c00 * (1.0 - fg) + c01 * fg
    c1 = c10 * (1.0 - fg) + c11 * fg
    return c0 * (1.0 - fb) + c1 * fb


def load_sample_320x180(path: Path = SAMPLE_JPG) -> np.ndarray:
    """Decode docs/sample.jpg and downsample to (180, 320, 3) float64 in [0, 1]."""
    img_u8: np.ndarray | None = None

    try:
        from PIL import Image  # type: ignore

        with Image.open(path) as im:
            img_u8 = np.asarray(im.convert("RGB"), dtype=np.uint8)
    except ImportError:
        img_u8 = None

    if img_u8 is None:
        with tempfile.TemporaryDirectory() as td:
            tmp_png = Path(td) / "sample.png"
            if shutil.which("sips"):
                subprocess.run(
                    ["sips", "-s", "format", "png", str(path), "--out", str(tmp_png)],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            elif shutil.which("ffmpeg"):
                subprocess.run(
                    ["ffmpeg", "-y", "-i", str(path), str(tmp_png)],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            elif shutil.which("convert"):
                subprocess.run(["convert", str(path), str(tmp_png)], check=True)
            else:
                raise RuntimeError("No JPEG decoder found (install Pillow or ensure sips/ffmpeg/convert is available)")
            img_u8 = read_png_rgb(tmp_png)

    h, w, _ = img_u8.shape
    if h == 540 and w == 960:
        # Exact 3x3 box average to 320x180
        return img_u8.astype(np.float64).reshape(180, 3, 320, 3, 3).mean(axis=(1, 3)) / 255.0

    # General bilinear fallback for other sample resolutions
    ys = np.linspace(0, h - 1, 180)
    xs = np.linspace(0, w - 1, 320)
    y0 = np.floor(ys).astype(np.int32)
    x0 = np.floor(xs).astype(np.int32)
    y1 = np.minimum(y0 + 1, h - 1)
    x1 = np.minimum(x0 + 1, w - 1)
    fy = (ys - y0)[:, None, None]
    fx = (xs - x0)[None, :, None]
    f = img_u8.astype(np.float64) / 255.0
    top = f[y0][:, x0] * (1.0 - fx) + f[y0][:, x1] * fx
    bot = f[y1][:, x0] * (1.0 - fx) + f[y1][:, x1] * fx
    return top * (1.0 - fy) + bot * fy


def classify_strength(strength: float) -> str:
    """Classify mean absolute RGB change (0-255 scale) into subtle / moderate / strong."""
    if strength < 6.0:
        return "subtle"
    if strength <= 15.0:
        return "moderate"
    return "strong"


def compute_profile_strength(strip_path: Path, sample_320x180: np.ndarray) -> tuple[float, str]:
    """Compute mean absolute channel change (0-255 scale) of a 33-pt PNG LUT on 320x180 sample."""
    lut33 = unpack_lut33_strip(read_png_rgb(strip_path))
    graded = apply_lut_trilinear(sample_320x180, lut33)
    raw = float(np.mean(np.abs(graded - sample_320x180)) * 255.0)
    strength = round(raw, 1)
    return strength, classify_strength(strength)


# ---------------------------------------------------------------------------
# Catalog & Monograph parser (INDEX.md + monographs/*.md -> docs/profiles.json)
# ---------------------------------------------------------------------------

def parse_monograph(path: Path) -> dict[str, object]:
    """Parse a monograph markdown file into structured sections for the web viewer."""
    text = path.read_text(encoding="utf-8")
    body_part, _, sources_part = text.partition("\n## Sources\n")

    lines = body_part.strip().splitlines()
    heading = lines[0].lstrip("#").strip() if lines else path.stem

    fields: list[dict[str, str]] = []
    for line in lines[1:]:
        m = re.match(r"^- \*\*(.+?):\*\*\s*(.+)$", line.strip())
        if m:
            fields.append({"label": m.group(1).strip(), "text": m.group(2).strip()})

    sources: list[str] = []
    note: str | None = None
    if sources_part:
        for line in sources_part.strip().splitlines():
            s = line.strip()
            if s.startswith("- "):
                sources.append(s[2:].strip())
            elif s.startswith("*Note:*"):
                note = s[len("*Note:*") :].strip()

    return {
        "heading": heading,
        "fields": fields,
        "sources": sources,
        "note": note,
    }


def build_catalog_json() -> dict[str, object]:
    """Build docs/profiles.json grouped by Part in the exact order of INDEX.md."""
    spec_by_cube = {spec.filename: spec for spec in build_lut.PROFILE_SPECS}
    sample_320 = load_sample_320x180(SAMPLE_JPG)
    parts: list[dict[str, object]] = []
    current_part: dict[str, object] | None = None
    seen_slugs: set[str] = set()

    for raw_line in INDEX_MD.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line.startswith("## Part "):
            current_part = {
                "title": line[3:].strip(),
                "summary": "",
                "profiles": [],
            }
            parts.append(current_part)
            continue

        if current_part is not None and not line.startswith("|") and line and not current_part["profiles"]:
            if not current_part["summary"]:
                current_part["summary"] = line
            continue

        if current_part is not None and line.startswith("| **"):
            cols = [c.strip() for c in line.strip("|").split("|")]
            if len(cols) < 6:
                continue
            catalog_id = cols[0].strip("*")
            profile_name = cols[1].strip("`")
            attribution = cols[2]
            mode_label = cols[3]
            mono_match = re.search(r"\((monographs/[^)]+\.md)\)", cols[4])
            cube_name = cols[5].strip("`").split("/")[-1]

            if cube_name not in spec_by_cube:
                raise KeyError(f"INDEX.md cube '{cube_name}' not found in build_lut.PROFILE_SPECS")
            if mono_match is None:
                raise ValueError(f"Could not parse monograph link in INDEX.md row: {line}")

            spec = spec_by_cube[cube_name]
            mono_rel = mono_match.group(1)
            mono_data = parse_monograph(REPO_ROOT / mono_rel)

            companion_note = None
            if catalog_id == "01c":
                companion_note = (
                    "Color-translation companion study (01c) to Gabriel Figueroa's monochrome Enamorada (1946) profile. "
                    "Shares Monograph 01."
                )

            strip_rel = f"luts/{spec.slug}.png"
            strength, strength_label = compute_profile_strength(DOCS_DIR / strip_rel, sample_320)

            current_part["profiles"].append(
                {
                    "id": catalog_id,
                    "slug": spec.slug,
                    "name": profile_name,
                    "attribution": attribution,
                    "mode": mode_label,
                    "strength": strength,
                    "strength_label": strength_label,
                    "lut_png": strip_rel,
                    "cube_file": f"luts/{spec.filename}",
                    "monograph_path": mono_rel,
                    "companion_note": companion_note,
                    "monograph": mono_data,
                }
            )
            seen_slugs.add(spec.slug)

    if len(seen_slugs) != len(build_lut.PROFILE_SPECS):
        missing = sorted({s.slug for s in build_lut.PROFILE_SPECS} - seen_slugs)
        raise RuntimeError(f"Catalog mismatch: missing slugs from INDEX.md: {missing}")

    return {
        "version": "1.5.0",
        "lut_size": WEB_LUT_SIZE,
        "strip_width": WEB_LUT_SIZE * WEB_LUT_SIZE,
        "strip_height": WEB_LUT_SIZE,
        "default_sample": "sample.jpg",
        "profile_count": len(seen_slugs),
        "parts": parts,
    }


# ---------------------------------------------------------------------------
# CLI build & verification
# ---------------------------------------------------------------------------

def build_all() -> None:
    WEB_LUTS_DIR.mkdir(parents=True, exist_ok=True)
    for spec in build_lut.PROFILE_SPECS:
        spec33 = replace(spec, size=WEB_LUT_SIZE)
        lut33 = build_lut.evaluate_profile(spec33)
        strip_u8 = pack_lut33_strip(lut33)
        out_path = WEB_LUTS_DIR / f"{spec.slug}.png"
        write_png_rgb(out_path, strip_u8)

    catalog = build_catalog_json()
    PROFILES_JSON.write_text(json.dumps(catalog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[BUILD] Wrote {len(build_lut.PROFILE_SPECS)} 33-point PNG LUTs to {WEB_LUTS_DIR.relative_to(REPO_ROOT)}/")
    print(f"[BUILD] Wrote catalog metadata to {PROFILES_JSON.relative_to(REPO_ROOT)}")


def verify_all() -> bool:
    if not FILTER_CHART_PNG.is_file():
        print(f"ERROR: Missing filter test chart: {FILTER_CHART_PNG}", file=sys.stderr)
        return False

    chart_u8 = read_png_rgb(FILTER_CHART_PNG)
    chart_f64 = chart_u8.astype(np.float64) / 255.0

    # Verify catalog JSON integrity
    if not PROFILES_JSON.is_file():
        print(f"ERROR: Missing {PROFILES_JSON}", file=sys.stderr)
        return False
    catalog = json.loads(PROFILES_JSON.read_text(encoding="utf-8"))
    catalog_slugs = []
    for part in catalog.get("parts", []):
        for p in part.get("profiles", []):
            catalog_slugs.append(p["slug"])
            png_path = DOCS_DIR / p["lut_png"]
            if not png_path.is_file():
                print(f"ERROR: Missing PNG referenced in profiles.json: {png_path}", file=sys.stderr)
                return False
            if not p.get("monograph", {}).get("fields"):
                print(f"ERROR: Empty monograph fields for {p['slug']}", file=sys.stderr)
                return False
            strength = p.get("strength")
            slabel = p.get("strength_label")
            if not isinstance(strength, (int, float)) or not np.isfinite(strength) or strength < 0:
                print(f"ERROR: Invalid strength for {p['slug']}: {strength}", file=sys.stderr)
                return False
            if slabel != classify_strength(float(strength)):
                print(f"ERROR: Mismatched strength_label for {p['slug']}: {strength} -> {slabel}", file=sys.stderr)
                return False
    if len(catalog_slugs) != len(build_lut.PROFILE_SPECS):
        print(
            f"ERROR: profiles.json count {len(catalog_slugs)} != {len(build_lut.PROFILE_SPECS)}",
            file=sys.stderr,
        )
        return False

    all_ok = True
    sizes_bytes: list[tuple[str, int]] = []
    errors_list: list[tuple[str, float, float]] = []

    for spec in build_lut.PROFILE_SPECS:
        png_path = WEB_LUTS_DIR / f"{spec.slug}.png"
        if not png_path.is_file():
            print(f"[VERIFY:FAIL] Missing {png_path}", file=sys.stderr)
            all_ok = False
            continue

        fsize = png_path.stat().st_size
        sizes_bytes.append((spec.slug, fsize))

        strip_u8 = read_png_rgb(png_path)
        if strip_u8.shape != (WEB_LUT_SIZE, WEB_LUT_SIZE * WEB_LUT_SIZE, 3):
            print(f"[VERIFY:FAIL] {spec.slug}: bad shape {strip_u8.shape}", file=sys.stderr)
            all_ok = False
            continue

        lut33 = unpack_lut33_strip(strip_u8)
        lut65 = build_lut.evaluate_profile(spec)

        out33 = apply_lut_trilinear(chart_f64, lut33)
        out65 = apply_lut_trilinear(chart_f64, lut65)
        diff = np.abs(out33 - out65)
        max_err = float(np.max(diff))
        rms_err = float(np.sqrt(np.mean(diff * diff)))
        errors_list.append((spec.slug, max_err, rms_err))

        ok = max_err <= MAX_ALLOWED_ERR
        status = "PASS" if ok else "FAIL"
        if not ok:
            all_ok = False
        print(
            f"[VERIFY-WEB:{status}] {spec.slug:38s} | size={fsize/1024:5.1f} KB | "
            f"max_err={max_err:.5f} ({max_err*255:.2f}/255) | rms={rms_err:.5f}"
        )

    total_bytes = sum(sz for _, sz in sizes_bytes)
    min_slug, min_sz = min(sizes_bytes, key=lambda x: x[1])
    max_slug, max_sz = max(sizes_bytes, key=lambda x: x[1])
    worst_slug, worst_max, worst_rms = max(errors_list, key=lambda x: x[1])
    mean_max = float(np.mean([e[1] for e in errors_list]))

    print(
        f"\n=== WEB LUT SUMMARY ({len(build_lut.PROFILE_SPECS)} profiles, "
        "33-pt PNG vs 65-pt float64 on filter_test_chart.png) ==="
    )
    print(f"  Total PNG size : {total_bytes / (1024 * 1024):.2f} MB ({total_bytes / 1024:.1f} KB)")
    print(f"  Min PNG size   : {min_sz / 1024:.1f} KB ({min_slug})")
    print(f"  Max PNG size   : {max_sz / 1024:.1f} KB ({max_slug})")
    print(f"  profiles.json  : {PROFILES_JSON.stat().st_size / 1024:.1f} KB")
    print(f"  Worst max_err  : {worst_max:.5f} ({worst_max * 255:.2f}/255, rms={worst_rms:.5f}) on {worst_slug}")
    print(f"  Mean max_err   : {mean_max:.5f} ({mean_max * 255:.2f}/255)")
    return all_ok


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build and verify 33-point web LUT PNG strips and docs/profiles.json."
    )
    parser.add_argument("--build", action="store_true", help="Generate docs/luts/*.png and docs/profiles.json.")
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Verify all 33-point PNG strips against 65-point LUTs.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    do_build = args.build or not args.verify
    do_verify = args.verify

    if do_build:
        build_all()
    if do_verify:
        return 0 if verify_all() else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
