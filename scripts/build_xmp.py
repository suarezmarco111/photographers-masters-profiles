#!/usr/bin/env python3
"""Compile and verify Adobe Lightroom / Camera Raw Enhanced Profiles (.xmp) from DPProfileSpec.

Implements the Adobe DNG SDK `dng_big_table` / `dng_rgb_table` binary format:
- 32x32x32 3D RGB lookup table evaluated analytically from each DPProfileSpec (zero resampling loss)
- 16-bit unsigned mod-65536 delta encoding relative to the 32-point identity lattice
- Little-endian binary stream: <4I header (1, 1, 3, size) + body (R-slowest, G-middle, B-fastest)
  + <3I footer (primaries=0 [sRGB], gamma=1 [sRGB], gamut=0 [clip]) + <2d amount range
  (0.0, 2.0) for color modes, (0.0, 1.0) for mono, toned_mono and palette-remap looks
- Uncompressed stream MD5 fingerprint (`crs:RGBTable` / `crs:Table_<MD5>`)
- Prefix <I uncompressed byte length + zlib stream, encoded with Adobe's 85-char XML-safe alphabet
- Camera-agnostic (`crs:CameraModelRestriction=""`), `crs:ConvertToGrayscale="False"` so spectral
  weighting and 19th-century substrate chemistry remain intact inside Lightroom.
"""

from __future__ import annotations

import argparse
from dataclasses import replace
import hashlib
from pathlib import Path
import struct
import sys
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape as xml_escape
import zipfile
import zlib

import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
XMP_DIR = REPO_ROOT / "lightroom-xmp"

sys.path.insert(0, str(SCRIPT_DIR))
import build_lut  # noqa: E402

# Adobe DNG SDK dng_big_table 85-char XML-attribute-safe Base-85 alphabet
ADOBE_B85_ALPHA = (
    "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
    ".-:+=^!/*?`'|()[]{}@%$#"
)
ADOBE_B85_DEC = {ch: idx for idx, ch in enumerate(ADOBE_B85_ALPHA)}

# Adobe DNG SDK dng_rgb_table color-space enums (sRGB)
PRIMARIES_SRGB = 0
GAMMA_SRGB = 1
GAMUT_CLIP = 0

DEFAULT_XMP_LUT_SIZE = 32
AMOUNT_MIN = 0.0
AMOUNT_MAX = 2.0
# Above 100% Lightroom extrapolates past the LUT. On black-and-white looks that brings the photo's
# own color back inverted (a red sign turns teal), so those modes stop at 100%.
AMOUNT_MAX_MONO = 1.0
MONO_MODES = ("mono", "toned_mono")
# Lightroom keeps using the copy it already has when a new file reuses its UUID. A changed profile
# therefore needs a new revision, which gives it a new UUID and a visible "v2" in its name.
# Revision 2: Amount limited to 100% (all black-and-white looks).
MONO_REVISION = 2
# Other profiles whose table changed after their first release, keyed by slug.
REVISIONS: dict[str, int] = {
    "hester-scowen-pillars-of-creation-1995": 2,  # new peach, gold and olive palette
}

GROUP_ORIGINS = "Masters — Origins of Photography"
GROUP_DARKROOM = "Masters — Darkroom, Landscape & Cibachrome"
GROUP_STREET = "Masters — Street & Reportage"
GROUP_CINEMA = "Masters — Anamorphic & CinemaScope"
GROUP_BEYOND = "Masters — Beyond the Visible"

# Curatorial ordering & group metadata keyed by DPProfileSpec.slug
CURATORIAL_META: dict[str, tuple[str, str]] = {
    # Part I — Origins of Photography (1826–1907)
    "niepce-view-from-le-gras-1826": (GROUP_ORIGINS, "01 1826 Niepce"),
    "daguerre-boulevard-du-temple-1838": (GROUP_ORIGINS, "02 1838 Daguerre"),
    "cornelius-self-portrait-1839": (GROUP_ORIGINS, "03 1839 Cornelius"),
    "bayard-drowned-man-1840": (GROUP_ORIGINS, "04 1840 Bayard"),
    "atkins-british-algae-cyanotype-1843": (GROUP_ORIGINS, "05 1843 Atkins Cyanotype"),
    "talbot-the-open-door-1844": (GROUP_ORIGINS, "06 1844 Talbot"),
    "beckmann-leipzig-studio-1848": (GROUP_ORIGINS, "07 1848 Beckmann"),
    "southworth-hawes-boston-skylight-1850": (GROUP_ORIGINS, "08 1850 Southworth Hawes"),
    "cameron-sir-john-herschel-1867": (GROUP_ORIGINS, "09 1867 Cameron"),
    "davison-the-onion-field-1890": (GROUP_ORIGINS, "10 1890 Davison Pinhole"),
    "stieglitz-winter-fifth-avenue-1893": (GROUP_ORIGINS, "11 1893 Stieglitz Platinum"),
    "lumiere-autochrome-1907": (GROUP_ORIGINS, "12 1907 Lumiere Autochrome"),
    # Part II — Masters of Cinematography (1919–2023)
    "figueroa-enamorada-1946": (GROUP_CINEMA, "01 Figueroa Enamorada 1946"),
    "figueroa-scope-translation": (GROUP_CINEMA, "01c Figueroa Scope Translation"),
    "kaufman-movie-camera-1929": (GROUP_CINEMA, "02 Kaufman Movie Camera 1929"),
    "toland-citizen-kane-1941": (GROUP_CINEMA, "03 Toland Citizen Kane 1941"),
    "nykvist-cries-and-whispers-1972": (GROUP_CINEMA, "04 Nykvist Cries and Whispers 1972"),
    "doyle-fallen-angels-1995": (GROUP_CINEMA, "05 Doyle Fallen Angels 1995"),
    "bitzer-broken-blossoms-1919": (GROUP_CINEMA, "06 Bitzer Broken Blossoms 1919"),
    "cardiff-black-narcissus-1947": (GROUP_CINEMA, "07 Cardiff Black Narcissus 1947"),
    "miyagawa-rashomon-1950": (GROUP_CINEMA, "08 Miyagawa Rashomon 1950"),
    "howe-sweet-smell-of-success-1957": (GROUP_CINEMA, "09 Howe Sweet Smell of Success 1957"),
    "young-lawrence-of-arabia-1962": (GROUP_CINEMA, "10 Young Lawrence of Arabia 1962"),
    "zsigmond-mccabe-and-mrs-miller-1971": (GROUP_CINEMA, "11 Zsigmond McCabe Mrs Miller 1971"),
    "willis-the-godfather-1972": (GROUP_CINEMA, "12 Willis The Godfather 1972"),
    "almendros-days-of-heaven-1978": (GROUP_CINEMA, "13 Almendros Days of Heaven 1978"),
    "storaro-apocalypse-now-1979": (GROUP_CINEMA, "14 Storaro Apocalypse Now 1979"),
    "muller-paris-texas-1984": (GROUP_CINEMA, "15 Muller Paris Texas 1984"),
    "ballhaus-goodfellas-1990": (GROUP_CINEMA, "16 Ballhaus Goodfellas 1990"),
    "kaminski-saving-private-ryan-1998": (GROUP_CINEMA, "17 Kaminski Saving Private Ryan 1998"),
    "hall-road-to-perdition-2002": (GROUP_CINEMA, "18 Hall Road to Perdition 2002"),
    "richardson-inglourious-basterds-2009": (GROUP_CINEMA, "19 Richardson Inglourious Basterds 2009"),
    "lubezki-the-revenant-2015": (GROUP_CINEMA, "20 Lubezki The Revenant 2015"),
    "deakins-blade-runner-2049-2017": (GROUP_CINEMA, "21 Deakins Blade Runner 2049 2017"),
    "van-hoytema-oppenheimer-2023": (GROUP_CINEMA, "22 van Hoytema Oppenheimer 2023"),
    "cronenweth-blade-runner-1982": (GROUP_CINEMA, "23 Cronenweth Blade Runner 1982"),
    "wolski-dark-city-1998": (GROUP_CINEMA, "24 Wolski Dark City 1998"),
    "pope-the-matrix-1999": (GROUP_CINEMA, "25 Pope The Matrix 1999"),
    "miranda-tron-legacy-2010": (GROUP_CINEMA, "26 Miranda Tron Legacy 2010"),
    # Part III — Fine-Art Darkroom, Landscape & Cibachrome (1866–1995)
    "adams-moonrise-hernandez-1941": (GROUP_DARKROOM, "01 Adams Moonrise Hernandez 1941"),
    "weston-pepper-no-30-1930": (GROUP_DARKROOM, "02 Weston Pepper No 30 1930"),
    "watkins-yosemite-valley-1866": (GROUP_DARKROOM, "03 Watkins Yosemite Valley 1866"),
    "porter-glen-canyon-1962": (GROUP_DARKROOM, "04 Porter Glen Canyon 1962"),
    "baltz-new-industrial-parks-1974": (GROUP_DARKROOM, "05 Baltz New Industrial Parks 1974"),
    "shore-uncommon-places-1974": (GROUP_DARKROOM, "06 Shore Uncommon Places 1974"),
    "burkett-intimations-of-paradise-1995": (GROUP_DARKROOM, "07 Burkett Intimations of Paradise 1995"),
    "goldin-ballad-of-sexual-dependency-1985": (GROUP_DARKROOM, "08 Goldin Ballad of Sexual Dependency 1985"),
    "manray-miller-solarization-1930": (GROUP_DARKROOM, "50 Man Ray Miller Solarization 1930"),
    # Part III — Street & Reportage (1932–1980)
    "cartier-bresson-gare-saint-lazare-1932": (GROUP_STREET, "01 Cartier-Bresson Gare Saint-Lazare 1932"),
    "moriyama-stray-dog-misawa-1971": (GROUP_STREET, "02 Moriyama Stray Dog Misawa 1971"),
    "gruyaert-made-in-belgium-1980": (GROUP_STREET, "03 Gruyaert Made in Belgium 1980"),
    # Part V — Beyond the Visible (1908–2013)
    "wood-infrared-landscapes-1910": (GROUP_BEYOND, "51 Wood Infrared Landscapes 1910"),
    "mosse-infra-2011": (GROUP_BEYOND, "52 Mosse Infra 2011"),
    "hale-solar-h-alpha-1908": (GROUP_BEYOND, "53 Hale Solar H-Alpha 1908"),
    "hester-scowen-pillars-of-creation-1995": (GROUP_BEYOND, "54 Hester Scowen Pillars of Creation 1995"),
    "hubble-heritage-horsehead-infrared-2013": (GROUP_BEYOND, "55 Hubble Heritage Horsehead Infrared 2013"),
}

XMP_TEMPLATE = """<x:xmpmeta xmlns:x="adobe:ns:meta/" x:xmptk="Adobe XMP Core 7.0-c000 1.000000, 0000/00/00-00:00:00        ">
 <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
  <rdf:Description rdf:about=""
    xmlns:crs="http://ns.adobe.com/camera-raw-settings/1.0/"
   crs:PresetType="Look"
   crs:Cluster=""
   crs:UUID="{uuid}"
   crs:SupportsAmount="True"
   crs:SupportsColor="True"
   crs:SupportsMonochrome="False"
   crs:SupportsHighDynamicRange="True"
   crs:SupportsNormalDynamicRange="True"
   crs:SupportsSceneReferred="True"
   crs:SupportsOutputReferred="True"
   crs:RequiresRGBTables="False"
   crs:CameraModelRestriction=""
   crs:Copyright="Copyright (c) 2026 Marco Suarez (@suarezmarco111) — All Rights Reserved. Personal use only; no resale or redistribution."
   crs:ContactInfo="https://github.com/suarezmarco111/photographers-masters-profiles"
   crs:Version="14.3"
   crs:ProcessVersion="11.0"
   crs:ConvertToGrayscale="False"
   crs:RGBTable="{md5}"
   crs:Table_{md5}="{table}"
   crs:HasSettings="True">
   <crs:Name>
    <rdf:Alt>
     <rdf:li xml:lang="x-default">{name}</rdf:li>
    </rdf:Alt>
   </crs:Name>
   <crs:ShortName>
    <rdf:Alt>
     <rdf:li xml:lang="x-default"/>
    </rdf:Alt>
   </crs:ShortName>
   <crs:SortName>
    <rdf:Alt>
     <rdf:li xml:lang="x-default">{sort_name}</rdf:li>
    </rdf:Alt>
   </crs:SortName>
   <crs:Group>
    <rdf:Alt>
     <rdf:li xml:lang="x-default">{group}</rdf:li>
    </rdf:Alt>
   </crs:Group>
   <crs:Description>
    <rdf:Alt>
     <rdf:li xml:lang="x-default">{description}</rdf:li>
    </rdf:Alt>
   </crs:Description>
  </rdf:Description>
 </rdf:RDF>
</x:xmpmeta>
"""


def adobe_b85_encode(raw: bytes) -> str:
    """Encode bytes using Adobe DNG SDK dng_big_table Base-85 (little-endian digits)."""
    out: list[str] = []
    alpha = ADOBE_B85_ALPHA
    for i in range(0, len(raw), 4):
        chunk = raw[i : i + 4]
        val = struct.unpack("<I", chunk + bytes(4 - len(chunk)))[0]
        n_chars = len(chunk) + 1
        for _ in range(n_chars):
            out.append(alpha[val % 85])
            val //= 85
    return "".join(out)


def adobe_b85_decode(text: str) -> bytes:
    """Decode Adobe DNG SDK dng_big_table Base-85 string back to bytes."""
    out = bytearray()
    dec = ADOBE_B85_DEC
    tail_bytes = {5: 4, 4: 3, 3: 2, 2: 1}
    for i in range(0, len(text), 5):
        chunk = text[i : i + 5]
        if len(chunk) not in tail_bytes:
            raise ValueError(f"Invalid Base-85 tail length: {len(chunk)}")
        val = 0
        mult = 1
        for ch in chunk:
            val += dec[ch] * mult
            mult *= 85
        out.extend(struct.pack("<I", val)[: tail_bytes[len(chunk)]])
    return bytes(out)


def identity_nop_ramp(size: int) -> np.ndarray:
    """DNG SDK integer identity ramp: (i * 65535 + (size // 2)) // (size - 1)."""
    idx = np.arange(size, dtype=np.int64)
    return (idx * 65535 + (size >> 1)) // (size - 1)


def encode_rgb_table(
    values_rgb: np.ndarray,
    primaries: int = PRIMARIES_SRGB,
    gamma: int = GAMMA_SRGB,
    gamut: int = GAMUT_CLIP,
    min_amount: float = AMOUNT_MIN,
    max_amount: float = AMOUNT_MAX,
) -> tuple[bytes, str, str]:
    """Serialize a (N, N, N, 3) float64 RGB table [R-slowest, G-mid, B-fastest] into DNG RGBTable format.

    Returns: (uncompressed_bytes, md5_upper_hex, base85_encoded_string).
    """
    if values_rgb.ndim != 4 or values_rgb.shape[3] != 3:
        raise ValueError(f"Expected (N, N, N, 3) array, got {values_rgb.shape}")
    size = values_rgb.shape[0]
    if values_rgb.shape[:3] != (size, size, size):
        raise ValueError(f"Expected cubic 3D LUT, got {values_rgb.shape[:3]}")

    nop = identity_nop_ramp(size)
    # In dng_rgb_table, axis 0 = R (slowest), axis 1 = G (middle), axis 2 = B (fastest).
    ident = np.stack(np.meshgrid(nop, nop, nop, indexing="ij"), axis=-1)
    quant = np.floor(np.clip(values_rgb, 0.0, 1.0) * 65535.0 + 0.5).astype(np.int64)
    deltas = ((quant - ident) % 65536).astype("<u2")

    header = struct.pack("<4I", 1, 1, 3, size)
    footer = struct.pack("<3I2d", primaries, gamma, gamut, float(min_amount), float(max_amount))
    raw_bytes = header + deltas.tobytes() + footer

    md5_hex = hashlib.md5(raw_bytes).hexdigest().upper()
    compressed = struct.pack("<I", len(raw_bytes)) + zlib.compress(raw_bytes, level=9)
    encoded = adobe_b85_encode(compressed)
    return raw_bytes, md5_hex, encoded


def decode_rgb_table(encoded: str) -> tuple[np.ndarray, dict[str, object], bytes]:
    """Decode an Adobe `crs:Table_<MD5>` string back into (N, N, N, 3) float64 RGB values + metadata."""
    compressed = adobe_b85_decode(encoded)
    if len(compressed) < 4:
        raise ValueError("Decoded payload shorter than 4-byte length prefix")
    uncompressed_len = struct.unpack_from("<I", compressed, 0)[0]
    raw_bytes = zlib.decompress(compressed[4:])
    if len(raw_bytes) != uncompressed_len:
        raise ValueError(f"Uncompressed size mismatch: got {len(raw_bytes)}, expected {uncompressed_len}")

    ver, tbl_type, dims, size = struct.unpack_from("<4I", raw_bytes, 0)
    expected_len = 16 + (size ** 3) * 3 * 2 + 28
    if len(raw_bytes) != expected_len:
        raise ValueError(f"Binary table size mismatch: got {len(raw_bytes)}, expected {expected_len}")

    deltas = np.frombuffer(raw_bytes, dtype="<u2", count=(size ** 3) * 3, offset=16).reshape(
        size, size, size, 3
    )
    primaries, gamma, gamut, min_amt, max_amt = struct.unpack_from(
        "<3I2d", raw_bytes, 16 + (size ** 3) * 6
    )

    nop = identity_nop_ramp(size)
    ident = np.stack(np.meshgrid(nop, nop, nop, indexing="ij"), axis=-1)
    quant = (deltas.astype(np.int64) + ident) % 65536
    values_rgb = quant.astype(np.float64) / 65535.0

    meta = {
        "version": ver,
        "table_type": tbl_type,
        "dims": dims,
        "size": size,
        "primaries": primaries,
        "gamma": gamma,
        "gamut": gamut,
        "min_amount": min_amt,
        "max_amount": max_amt,
        "md5": hashlib.md5(raw_bytes).hexdigest().upper(),
    }
    return values_rgb, meta, raw_bytes


def xmp_filename_for_spec(spec: build_lut.DPProfileSpec) -> str:
    """Derive a clean, filesystem-safe .xmp filename matching the .cube naming stem."""
    stem = spec.filename.removesuffix("_65pt.cube").removesuffix(".cube")
    return f"{stem}.xmp"


def revision_for_spec(spec: build_lut.DPProfileSpec) -> int:
    """Lightroom revision of a profile. Raise it whenever the profile's table changes."""
    return REVISIONS.get(spec.slug, MONO_REVISION if spec.mode in MONO_MODES else 1)


def deterministic_uuid_for_spec(spec: build_lut.DPProfileSpec, revision: int | None = None) -> str:
    """Generate a deterministic 32-char uppercase hex UUID (no hyphens) per profile slug and revision."""
    revision = revision or revision_for_spec(spec)
    suffix = "" if revision == 1 else f"/v{revision}"
    return hashlib.md5(f"masters-profiles-xmp/{spec.slug}{suffix}".encode("utf-8")).hexdigest().upper()


def lightroom_name_for_spec(spec: build_lut.DPProfileSpec) -> str:
    """Name shown in Lightroom, with the revision when it is not the first."""
    revision = revision_for_spec(spec)
    return spec.title if revision == 1 else f"{spec.title} v{revision}"


def retired_uuids() -> set[str]:
    """UUIDs of earlier revisions, which may still be stored in Lightroom."""
    return {
        deterministic_uuid_for_spec(spec, old)
        for spec in build_lut.PROFILE_SPECS
        for old in range(1, revision_for_spec(spec))
    }


def evaluate_spec_rgb_order(spec: build_lut.DPProfileSpec, size: int = DEFAULT_XMP_LUT_SIZE) -> np.ndarray:
    """Evaluate DPProfileSpec on an NxNxN cube and return (R, G, B, 3) float64 array."""
    spec_n = replace(spec, size=size)
    # build_lut.evaluate_profile returns (B, G, R, 3); transpose to (R, G, B, 3) for DNG RGBTable.
    cube_bgr = build_lut.evaluate_profile(spec_n)
    return np.transpose(cube_bgr, (2, 1, 0, 3)).copy()


def max_amount_for_spec(spec: build_lut.DPProfileSpec) -> float:
    """Upper limit of Lightroom's profile Amount: 1.0 for black-and-white and palette-remap looks, else 2.0.

    A palette remap replaces colors, so going past 100% overshoots (red turns gold, then green).
    """
    return AMOUNT_MAX_MONO if spec.mode in MONO_MODES or spec.palette_warm_stops else AMOUNT_MAX


def write_xmp(spec: build_lut.DPProfileSpec, out_dir: Path = XMP_DIR, size: int = DEFAULT_XMP_LUT_SIZE) -> Path:
    """Compile and write a Lightroom Enhanced Profile (.xmp) for a DPProfileSpec."""
    values_rgb = evaluate_spec_rgb_order(spec, size=size)
    _, md5_hex, encoded = encode_rgb_table(values_rgb, max_amount=max_amount_for_spec(spec))

    group, sort_name = CURATORIAL_META.get(spec.slug, (GROUP_CINEMA, spec.title))
    desc_parts = [f"Credit: {spec.dp_credit}", f"Reference: {spec.reference_work}"]
    if spec.optical_note:
        desc_parts.append(spec.optical_note)
    description = " | ".join(desc_parts)

    xml_text = XMP_TEMPLATE.format(
        uuid=deterministic_uuid_for_spec(spec),
        md5=md5_hex,
        table=encoded,
        name=xml_escape(lightroom_name_for_spec(spec)),
        sort_name=xml_escape(sort_name),
        group=xml_escape(group),
        description=xml_escape(description),
    )

    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / xmp_filename_for_spec(spec)
    out_path.write_text(xml_text, encoding="utf-8", newline="\n")
    return out_path


def verify_xmp(
    path: Path,
    spec: build_lut.DPProfileSpec,
    expected_size: int = DEFAULT_XMP_LUT_SIZE,
) -> tuple[bool, list[str], dict[str, object]]:
    """Round-trip verify an .xmp Enhanced Profile for Lightroom compatibility and numeric fidelity."""
    errors: list[str] = []
    info: dict[str, object] = {}

    if not path.is_file():
        return False, [f"File does not exist: {path}"], info

    try:
        root = ET.fromstring(path.read_text(encoding="utf-8"))
    except ET.ParseError as exc:
        return False, [f"XML parse error: {exc}"], info

    ns = {
        "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
        "crs": "http://ns.adobe.com/camera-raw-settings/1.0/",
    }
    desc = root.find(".//rdf:Description", ns)
    if desc is None:
        return False, ["Missing rdf:Description element"], info

    crs = f"{{{ns['crs']}}}"
    preset_type = desc.attrib.get(f"{crs}PresetType")
    uuid_val = desc.attrib.get(f"{crs}UUID", "")
    conv_gray = desc.attrib.get(f"{crs}ConvertToGrayscale")
    supp_color = desc.attrib.get(f"{crs}SupportsColor")
    cam_restrict = desc.attrib.get(f"{crs}CameraModelRestriction")
    rgb_table_md5 = desc.attrib.get(f"{crs}RGBTable", "")

    if preset_type != "Look":
        errors.append(f"PresetType must be 'Look', got {preset_type!r}")
    if len(uuid_val) != 32 or not all(c in "0123456789ABCDEF" for c in uuid_val):
        errors.append(f"UUID must be 32 uppercase hex chars, got {uuid_val!r}")
    elif uuid_val != deterministic_uuid_for_spec(spec):
        errors.append(f"UUID does not match revision {revision_for_spec(spec)} of {spec.slug}")
    if conv_gray != "False":
        errors.append(f"ConvertToGrayscale must be 'False' to preserve spectral LUT weights, got {conv_gray!r}")
    if supp_color != "True":
        errors.append(f"SupportsColor must be 'True', got {supp_color!r}")
    if cam_restrict != "":
        errors.append(f"CameraModelRestriction should be empty for camera-agnostic profiles, got {cam_restrict!r}")
    if len(rgb_table_md5) != 32:
        errors.append(f"Invalid crs:RGBTable MD5: {rgb_table_md5!r}")

    table_attr = f"{crs}Table_{rgb_table_md5}"
    encoded_table = desc.attrib.get(table_attr)
    if not encoded_table:
        errors.append(f"Missing payload attribute crs:Table_{rgb_table_md5}")
        return False, errors, info

    try:
        decoded_rgb, tbl_meta, _ = decode_rgb_table(encoded_table)
    except Exception as exc:  # noqa: BLE001
        return False, [f"Failed decoding crs:Table_{rgb_table_md5}: {exc}"], info

    if tbl_meta["md5"] != rgb_table_md5:
        errors.append(f"MD5 mismatch: header={rgb_table_md5}, decoded={tbl_meta['md5']}")
    if (tbl_meta["version"], tbl_meta["table_type"], tbl_meta["dims"], tbl_meta["size"]) != (
        1,
        1,
        3,
        expected_size,
    ):
        errors.append(f"Unexpected binary header: {tbl_meta}")
    if (tbl_meta["primaries"], tbl_meta["gamma"], tbl_meta["gamut"]) != (
        PRIMARIES_SRGB,
        GAMMA_SRGB,
        GAMUT_CLIP,
    ):
        errors.append(f"Unexpected color space footer: {tbl_meta}")
    expected_amounts = (AMOUNT_MIN, max_amount_for_spec(spec))
    if (tbl_meta["min_amount"], tbl_meta["max_amount"]) != expected_amounts:
        errors.append(
            f"Amount range must be {expected_amounts} for mode {spec.mode!r}, "
            f"got {(tbl_meta['min_amount'], tbl_meta['max_amount'])}"
        )

    # Round-trip numeric accuracy against analytical spec evaluation
    expected_rgb = evaluate_spec_rgb_order(spec, size=expected_size)
    max_err = float(np.max(np.abs(decoded_rgb - expected_rgb)))
    if max_err > 1.6e-5:
        errors.append(f"Round-trip quantization error too high: {max_err:.7f}")

    # Neutral diagonal monotonicity (or controlled reversal) & primary orientation check
    idx = np.arange(expected_size)
    neutral = decoded_rgb[idx, idx, idx]
    neutral_luma = 0.2126 * neutral[:, 0] + 0.7152 * neutral[:, 1] + 0.0722 * neutral[:, 2]
    if spec.reversal_depth <= 0.0:
        if np.any(np.diff(neutral_luma) < -1e-4):
            errors.append("Decoded neutral diagonal is not monotonic")
    else:
        mid_idx = expected_size // 2
        if np.any(np.diff(neutral_luma[: mid_idx + 1]) < -1e-4):
            errors.append("Decoded reversal profile shadows/midtones (0–50%) are not monotonic")
        if not (float(np.max(neutral_luma)) > float(neutral_luma[-1]) + 0.05):
            errors.append("Decoded reversal profile did not invert highlights as expected")
        if float(neutral_luma[-1]) < 0.10:
            errors.append(f"Decoded reversal profile white collapsed too close to black ({neutral_luma[-1]:.4f})")

    # Pure Red = [N-1, 0, 0], Pure Green = [0, N-1, 0], Pure Blue = [0, 0, N-1]
    pure_r = decoded_rgb[-1, 0, 0]
    pure_g = decoded_rgb[0, -1, 0]
    pure_b = decoded_rgb[0, 0, -1]
    if spec.mode == "mono":
        max_dev = float(np.max(np.abs(decoded_rgb - decoded_rgb[..., 0:1])))
        if max_dev > 1.6e-5:
            errors.append(f"Mono XMP profile has chroma deviation {max_dev:.6f}")
    if spec.mode in MONO_MODES:
        rec709 = np.array([0.2126, 0.7152, 0.0722], dtype=np.float64)
        luma_r = float(np.dot(pure_r, rec709))
        luma_b = float(np.dot(pure_b, rec709))
        w_r, _, w_b = spec.mono_weights
        if w_r > w_b and not (luma_r > luma_b):
            errors.append(f"R/B orientation mismatch: pure_r luma {luma_r:.4f} <= pure_b luma {luma_b:.4f}")
        elif w_b > w_r and not (luma_b > luma_r):
            errors.append(f"R/B orientation mismatch: pure_b luma {luma_b:.4f} <= pure_r luma {luma_r:.4f}")
    elif spec.palette_warm_stops:
        # A palette may turn bright red blue on purpose, so compare with the spec's own primaries.
        if float(np.max(np.abs(np.stack([pure_r, pure_g, pure_b]) - build_lut.palette_primaries(spec)))) > 5e-5:
            errors.append("R/G/B primary channel swap detected in decoded RGBTable")
        if float(np.max(np.abs(neutral - neutral[:, 0:1]))) > 5e-5:
            errors.append("Palette profile tints neutral grays")
    elif spec.mode == "color":
        if not (pure_r[0] > pure_r[2] and pure_b[2] > pure_b[0] and pure_g[1] > pure_g[0]):
            errors.append("R/G/B primary channel swap detected in decoded RGBTable")
    elif spec.mode == "false_color":
        # Expected color-infrared layout: green (foliage) -> red-dominant, blue -> blue-dominant,
        # red -> yellow (red and green both well above blue). Neutrals must stay neutral.
        if not (
            pure_g[0] > pure_g[1] + 0.05
            and pure_b[2] > pure_b[0] + 0.05
            and min(pure_r[0], pure_r[1]) > pure_r[2] + 0.05
        ):
            errors.append("False-color channel layout is wrong or axes are swapped")
        if float(np.max(np.abs(neutral - neutral[:, 0:1]))) > 5e-5:
            errors.append("False-color profile tints neutral grays")

    name_el = desc.find("crs:Name/rdf:Alt/rdf:li", ns)
    group_el = desc.find("crs:Group/rdf:Alt/rdf:li", ns)
    if name_el is None or name_el.text != lightroom_name_for_spec(spec):
        errors.append(f"Name must be {lightroom_name_for_spec(spec)!r}")
    info.update(
        {
            "uuid": uuid_val,
            "md5": rgb_table_md5,
            "name": name_el.text if name_el is not None else "",
            "group": group_el.text if group_el is not None else "",
            "size": expected_size,
            "bytes": path.stat().st_size,
            "max_err": max_err,
        }
    )
    return len(errors) == 0, errors, info


def bundle_zip(xmp_paths: list[Path], zip_path: Path) -> Path:
    """Package all .xmp profiles into a single ZIP ready for Lightroom's Import Profiles dialog."""
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for p in sorted(xmp_paths):
            zf.write(p, arcname=p.name)
    return zip_path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build and verify Adobe Lightroom .xmp Enhanced Profiles from DPProfileSpec."
    )
    parser.add_argument(
        "--build",
        action="store_true",
        help="Generate .xmp files into lightroom-xmp/ (default unless --verify is passed alone).",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Round-trip decode and validate generated .xmp files.",
    )
    parser.add_argument(
        "--zip",
        action="store_true",
        help="Also bundle all generated .xmp files into lightroom-xmp/Masters_Lightroom_Profiles.zip for one-click Lightroom import.",
    )
    parser.add_argument(
        "--size",
        type=int,
        default=DEFAULT_XMP_LUT_SIZE,
        help="3D RGBTable grid size (default 32 for universal Lightroom Classic & Cloud compatibility).",
    )
    parser.add_argument(
        "--profile",
        choices=[s.slug for s in build_lut.PROFILE_SPECS],
        help="Restrict build/verify to a single profile slug.",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=XMP_DIR,
        help="Output directory for .xmp files (defaults to <repo-root>/lightroom-xmp).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.size < 2 or args.size > 64:
        print(f"ERROR: --size must be between 2 and 64 (got {args.size})", file=sys.stderr)
        return 2

    specs = (
        tuple(s for s in build_lut.PROFILE_SPECS if s.slug == args.profile)
        if args.profile
        else build_lut.PROFILE_SPECS
    )
    out_dir = args.out_dir.resolve()
    do_build = args.build or not args.verify

    built_paths: list[Path] = []
    if do_build:
        for spec in specs:
            out_path = write_xmp(spec, out_dir=out_dir, size=args.size)
            built_paths.append(out_path)
            rel = out_path.relative_to(REPO_ROOT) if out_path.is_relative_to(REPO_ROOT) else out_path
            print(f"[BUILD-XMP] {rel} ({out_path.stat().st_size:,} bytes)")

    all_ok = True
    if args.verify:
        seen_uuids: dict[str, str] = {}
        for spec in specs:
            xmp_path = out_dir / xmp_filename_for_spec(spec)
            ok, errors, info = verify_xmp(xmp_path, spec, expected_size=args.size)
            uuid_val = str(info.get("uuid", ""))
            if uuid_val:
                if uuid_val in seen_uuids:
                    ok = False
                    errors.append(f"Duplicate UUID {uuid_val} shared with {seen_uuids[uuid_val]}")
                else:
                    seen_uuids[uuid_val] = xmp_path.name
            status = "PASS" if ok else "FAIL"
            rel = xmp_path.relative_to(REPO_ROOT) if xmp_path.is_relative_to(REPO_ROOT) else xmp_path
            print(
                f"[VERIFY-XMP:{status}] {rel} | group={info.get('group')} | "
                f"md5={str(info.get('md5', ''))[:8]} | max_err={info.get('max_err', 0.0):.2e}"
            )
            for err in errors:
                print(f"  ERROR: {err}", file=sys.stderr)
            if not ok:
                all_ok = False

    if args.zip and all_ok:
        xmp_paths = built_paths or [out_dir / xmp_filename_for_spec(s) for s in specs]
        zip_path = bundle_zip(xmp_paths, out_dir / "Masters_Lightroom_Profiles.zip")
        rel = zip_path.relative_to(REPO_ROOT) if zip_path.is_relative_to(REPO_ROOT) else zip_path
        print(f"[ZIP] {rel} ({zip_path.stat().st_size:,} bytes, {len(xmp_paths)} profiles)")

    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
