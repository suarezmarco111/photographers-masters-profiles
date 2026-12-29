#!/usr/bin/env python3
"""Generate and verify 65-point 3D .cube LUTs for Masters — Anamorphic & CinemaScope Profiles.

Mandates enforced here:
- Path safety: resolves paths relative to repo root (`Path(__file__).resolve().parent.parent`).
- No baked vignettes or spatial framing guides inside .cube LUTs.
- Spec-compliant Adobe .cube 3D ordering: Red varies fastest, Green middle, Blue slowest.
- Deterministic, camera-literate tonal/chromatic transforms with `--verify` validation.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import sys
from typing import Literal

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
LUTS_DIR = REPO_ROOT / "luts"
DEFAULT_LUT_SIZE = 65


@dataclass(frozen=True)
class DPProfileSpec:
    """Declarative specification for a cinematographer tonal/color study LUT."""

    slug: str
    filename: str
    title: str
    dp_credit: str
    reference_work: str
    mode: Literal["mono", "toned_mono", "color", "false_color"]
    size: int = DEFAULT_LUT_SIZE
    # Linear-light channel weights for monochrome / toned_mono conversion (must sum to 1.0)
    mono_weights: tuple[float, float, float] = (0.2126, 0.7152, 0.0722)
    # 3-stop substrate/chemistry toning multipliers for historical toned_mono processes
    tone_shadow_rgb: tuple[float, float, float] = (1.0, 1.0, 1.0)
    tone_mid_rgb: tuple[float, float, float] = (1.0, 1.0, 1.0)
    tone_highlight_rgb: tuple[float, float, float] = (1.0, 1.0, 1.0)
    # Filmic normalized-logistic tone curve parameters (applied in perceptual space)
    contrast: float = 3.2
    pivot: float = 0.46
    midtone_gamma: float = 1.0
    black_floor: float = 0.015
    white_ceiling: float = 0.985
    # Color-study parameters (ignored when mode == "mono")
    saturation: float = 1.0
    sky_darken: float = 0.0
    color_matrix: tuple[
        tuple[float, float, float],
        tuple[float, float, float],
        tuple[float, float, float],
    ] = (
        (1.0, 0.0, 0.0),
        (0.0, 1.0, 0.0),
        (0.0, 0.0, 1.0),
    )
    split_shadow_rgb: tuple[float, float, float] = (0.0, 0.0, 0.0)
    split_highlight_rgb: tuple[float, float, float] = (0.0, 0.0, 0.0)
    # Physical pre-flashing (uniform linear base fog before characteristic curve)
    flash_rgb_lin: tuple[float, float, float] = (0.0, 0.0, 0.0)
    # Subtractive Hazeltine printer-light balance in linear light (each channel <= 1.0)
    white_balance_lin: tuple[float, float, float] = (1.0, 1.0, 1.0)
    # ENR / bleach-bypass silver-retention overlay strength [0.0, 1.0]
    bleach_bypass: float = 0.0
    # Optional Sabattier / pseudo-solarization tonal reversal on mono curves (disabled when reversal_depth == 0.0)
    reversal_start: float = 0.55
    reversal_full: float = 1.00
    reversal_depth: float = 0.0
    # Estimated near-infrared response: foliage lift applied in linear light (disabled when ir_gain == 0.0)
    ir_gain: float = 0.0
    # false_color only: linear-light rows for the green and blue outputs (red output = estimated infrared)
    ir_green_row: tuple[float, float, float] = (0.85, 0.15, 0.0)
    ir_blue_row: tuple[float, float, float] = (0.0, 0.85, 0.15)
    # color only: palette remap. Warm (red) color is replaced by a color that depends on the red level,
    # greens/teals and blues by one color each; neutral grays stay neutral (disabled when empty).
    # Each stop is (red level, output RGB), in display (sRGB-encoded) values. When set, the matrix,
    # white-balance, flash, sky, bleach-bypass and split-tone parameters are not used.
    palette_warm_stops: tuple[tuple[float, tuple[float, float, float]], ...] = ()
    palette_teal_rgb: tuple[float, float, float] = (0.0, 1.0, 1.0)
    palette_blue_rgb: tuple[float, float, float] = (0.0, 0.0, 1.0)
    optical_note: str = ""


PROFILE_SPECS: tuple[DPProfileSpec, ...] = (
    DPProfileSpec(
        slug="figueroa-enamorada-1946",
        filename="Figueroa_Enamorada_1946_65pt.cube",
        title="Figueroa — Enamorada (1946)",
        dp_credit="Gabriel Figueroa (camera/lighting; staging context: Emilio Fernández)",
        reference_work="Enamorada (1946)",
        mode="mono",
        # Wratten #23A (light red / red-orange) panchromatic filter class (Kodak Pub. B-3: ~50% cut-on
        # at ~580 nm, >80% past 600 nm) with -0.08 B opponent compensation for sRGB primary crosstalk:
        # deepens blue sky to ~28% (darker than yellow/orange, lighter than Adams #25) while keeping
        # sculpted silver midtones and neutral grays invariant (sum = 1.00).
        mono_weights=(0.96, 0.12, -0.08),
        contrast=3.5,
        pivot=0.46,
        midtone_gamma=1.04,
        black_floor=0.015,
        white_ceiling=0.985,
        optical_note="Spherical 35mm monochrome heritage; desktop tonal study for Sirui 1.33x / Scope 2.39.",
    ),
    DPProfileSpec(
        slug="kaufman-movie-camera-1929",
        filename="Kaufman_MovieCamera_1929_65pt.cube",
        title="Kaufman — Man with a Movie Camera (1929)",
        dp_credit="Mikhail Kaufman (camera/cinematography)",
        reference_work="Man with a Movie Camera (1929)",
        mode="mono",
        # Early 1929 ortho-to-panchromatic transitional response: red-attenuated, gritty silver midtones.
        mono_weights=(0.16, 0.54, 0.30),
        contrast=4.1,
        pivot=0.45,
        midtone_gamma=0.98,
        black_floor=0.025,
        white_ceiling=0.975,
        optical_note="Early cinema orthochromatic/panchromatic sensibility translated to desktop monochrome.",
    ),
    DPProfileSpec(
        slug="figueroa-scope-translation",
        filename="Figueroa_Scope_Translation_65pt.cube",
        title="Figueroa — Scope Translation",
        dp_credit="Gabriel Figueroa (tonal architecture translated to color study)",
        reference_work="Enamorada (1946) / mid-century Mexican cinema color translation",
        mode="color",
        contrast=2.9,
        pivot=0.46,
        midtone_gamma=1.03,
        black_floor=0.015,
        white_ceiling=0.985,
        saturation=0.90,
        # Subtle sky-blue luminance weighting echoing Figueroa's filtered skies without clipping hue.
        sky_darken=0.24,
        # Row-normalized dye-restraint matrix (preserves neutral gray axis exactly).
        color_matrix=(
            (0.94, 0.05, 0.01),
            (0.05, 0.90, 0.05),
            (0.02, 0.08, 0.90),
        ),
        split_shadow_rgb=(-0.004, 0.000, 0.005),
        split_highlight_rgb=(0.004, 0.001, -0.004),
        optical_note="Color study for Sirui 1.33x / Scope 2.39 pipelines; no baked vignette or framing guides.",
    ),
    DPProfileSpec(
        slug="toland-citizen-kane-1941",
        filename="Toland_CitizenKane_1941_65pt.cube",
        title="Toland — Citizen Kane (1941)",
        dp_credit="Gregg Toland (deep-focus optical/lighting authorship; director/staging: Orson Welles)",
        reference_work="Citizen Kane (1941)",
        mode="mono",
        # Balanced Eastman Super-XX panchromatic response with deep carbon-arc contrast separation.
        mono_weights=(0.30, 0.56, 0.14),
        contrast=4.3,
        pivot=0.44,
        midtone_gamma=1.06,
        black_floor=0.008,
        white_ceiling=0.990,
        optical_note="1.37:1 coated wide-angle pan-focus monochrome heritage; stop down for Sirui 1.33x / Scope 2.39.",
    ),
    DPProfileSpec(
        slug="nykvist-cries-and-whispers-1972",
        filename="Nykvist_CriesAndWhispers_1972_65pt.cube",
        title="Nykvist — Cries and Whispers (1972)",
        dp_credit="Sven Nykvist (single-source natural-light cinematography; director/staging: Ingmar Bergman)",
        reference_work="Cries and Whispers (1972)",
        mode="color",
        contrast=2.4,
        pivot=0.47,
        midtone_gamma=0.99,
        black_floor=0.014,
        white_ceiling=0.988,
        saturation=0.94,
        sky_darken=0.0,
        # Eastman 5254 tungsten restraint: intact crimson/red, supple skin, quiet northern window shadows.
        color_matrix=(
            (0.97, 0.02, 0.01),
            (0.03, 0.93, 0.04),
            (0.02, 0.06, 0.92),
        ),
        split_shadow_rgb=(-0.002, 0.000, 0.003),
        split_highlight_rgb=(0.003, 0.001, -0.002),
        optical_note="Spherical 1.66:1 single-source window-light color negative; flag stray flares on Sirui 1.33x / Scope 2.39.",
    ),
    DPProfileSpec(
        slug="doyle-fallen-angels-1995",
        filename="Doyle_FallenAngels_1995_65pt.cube",
        title="Doyle — Fallen Angels (1995)",
        dp_credit="Christopher Doyle (sole DP; director/staging: Wong Kar-wai)",
        reference_work="Fallen Angels (1995)",
        mode="color",
        contrast=3.6,
        pivot=0.44,
        midtone_gamma=1.03,
        black_floor=0.006,
        white_ceiling=0.992,
        saturation=1.08,
        sky_darken=0.0,
        # Mixed urban night practicals: uncorrected fluorescent green-cyan vs warm sodium/tungsten accents.
        color_matrix=(
            (0.96, 0.04, 0.00),
            (0.00, 0.95, 0.05),
            (0.01, 0.09, 0.90),
        ),
        split_shadow_rgb=(-0.006, 0.014, 0.010),
        split_highlight_rgb=(0.014, 0.004, -0.012),
        optical_note="Pushed 35mm nocturnal Hong Kong tungsten negative; reserve for tight mixed-practical Scope 2.39 frames.",
    ),
    DPProfileSpec(
        slug="bitzer-broken-blossoms-1919",
        filename="Bitzer_BrokenBlossoms_1919_65pt.cube",
        title="Bitzer — Broken Blossoms (1919)",
        dp_credit="G. W. 'Billy' Bitzer (principal DP; director: D. W. Griffith; portrait inserts: Hendrik Sartov)",
        reference_work="Broken Blossoms (1919)",
        mode="mono",
        # Silent-era red-blind orthochromatic sensitivity: pale porcelain skin, dark lips, misty luminous blue/green.
        mono_weights=(0.06, 0.56, 0.38),
        contrast=2.5,
        pivot=0.49,
        midtone_gamma=0.92,
        black_floor=0.038,
        white_ceiling=0.968,
        optical_note="Silent-era 1.33:1 orthochromatic haze study; desktop tonal translation with no synthetic iris vignette.",
    ),
    DPProfileSpec(
        slug="cardiff-black-narcissus-1947",
        filename="Cardiff_BlackNarcissus_1947_65pt.cube",
        title="Cardiff — Black Narcissus (1947)",
        dp_credit="Jack Cardiff (Three-Strip Technicolor DP; directors: Michael Powell & Emeric Pressburger)",
        reference_work="Black Narcissus (1947)",
        mode="color",
        contrast=3.1,
        pivot=0.46,
        midtone_gamma=1.01,
        black_floor=0.012,
        white_ceiling=0.988,
        saturation=1.14,
        sky_darken=0.08,
        # Three-Strip imbibition dye richness: sculptural crimson, emerald, and cobalt with luminous skin.
        color_matrix=(
            (0.98, 0.02, 0.00),
            (0.02, 0.94, 0.04),
            (0.01, 0.04, 0.95),
        ),
        split_shadow_rgb=(-0.005, 0.000, 0.008),
        split_highlight_rgb=(0.008, 0.003, -0.006),
        optical_note="Three-Strip Technicolor dye-transfer study; requires deliberate wardrobe/lighting color contrast.",
    ),
    DPProfileSpec(
        slug="miyagawa-rashomon-1950",
        filename="Miyagawa_Rashomon_1950_65pt.cube",
        title="Miyagawa — Rashomon (1950)",
        dp_credit="Kazuo Miyagawa (sole DP; director/staging: Akira Kurosawa)",
        reference_work="Rashomon (1950)",
        mode="mono",
        # Direct-sun canopy panchromatic: crisp green foliage separation, sparkling highlights, deep woodland ink.
        mono_weights=(0.24, 0.64, 0.12),
        contrast=3.9,
        pivot=0.47,
        midtone_gamma=1.02,
        black_floor=0.010,
        white_ceiling=0.995,
        optical_note="Spherical 35mm dappled-forest monochrome; preserve specular foliage highlights on Sirui 1.33x / Scope 2.39.",
    ),
    DPProfileSpec(
        slug="howe-sweet-smell-of-success-1957",
        filename="Howe_SweetSmellOfSuccess_1957_65pt.cube",
        title="Howe — Sweet Smell of Success (1957)",
        dp_credit="James Wong Howe (sole DP; director/staging: Alexander Mackendrick)",
        reference_work="Sweet Smell of Success (1957)",
        mode="mono",
        # Wet-asphalt nocturnal Times Square noir: hard specular snap, deep obsidian blacks, crisp panchromatic balance.
        mono_weights=(0.28, 0.52, 0.20),
        contrast=4.8,
        pivot=0.43,
        midtone_gamma=1.08,
        black_floor=0.004,
        white_ceiling=0.994,
        optical_note="1.85:1 nocturnal low-key monochrome noir; engineered for wet streets and hard practicals on Scope 2.39.",
    ),
    DPProfileSpec(
        slug="young-lawrence-of-arabia-1962",
        filename="Young_LawrenceOfArabia_1962_65pt.cube",
        title="Young — Lawrence of Arabia (1962)",
        dp_credit="Freddie Young (principal DP; director: David Lean; second unit: Nicolas Roeg, Skeets Kelly)",
        reference_work="Lawrence of Arabia (1962)",
        mode="color",
        contrast=2.8,
        pivot=0.47,
        midtone_gamma=0.99,
        black_floor=0.012,
        white_ceiling=0.992,
        saturation=1.04,
        sky_darken=0.14,
        # Super Panavision 70 desert daylight: luminous sandstone ochre against deep cobalt horizon sky.
        color_matrix=(
            (0.96, 0.04, 0.00),
            (0.04, 0.92, 0.04),
            (0.00, 0.05, 0.95),
        ),
        split_shadow_rgb=(-0.002, 0.000, 0.004),
        split_highlight_rgb=(0.009, 0.004, -0.008),
        optical_note="Super Panavision 70 (65mm, 2.20:1) desert horizon clarity translated to Sirui 1.33x / Scope 2.39.",
    ),
    DPProfileSpec(
        slug="zsigmond-mccabe-and-mrs-miller-1971",
        filename="Zsigmond_McCabeAndMrsMiller_1971_65pt.cube",
        title="Zsigmond — McCabe & Mrs. Miller (1971)",
        dp_credit="Vilmos Zsigmond (sole DP; director/staging: Robert Altman)",
        reference_work="McCabe & Mrs. Miller (1971)",
        mode="color",
        contrast=2.2,
        pivot=0.48,
        midtone_gamma=1.00,
        black_floor=0.018,
        white_ceiling=0.962,
        saturation=0.76,
        sky_darken=0.0,
        # Physical pre-flashed negative: uniform warm sepia-amber linear fog veil lifting shadows organically.
        flash_rgb_lin=(0.014, 0.009, 0.004),
        white_balance_lin=(1.00, 0.96, 0.88),
        color_matrix=(
            (0.93, 0.06, 0.01),
            (0.06, 0.89, 0.05),
            (0.03, 0.09, 0.88),
        ),
        split_shadow_rgb=(0.010, 0.004, -0.008),
        split_highlight_rgb=(0.008, 0.003, -0.006),
        optical_note="Native 2.35:1 Panavision anamorphic pre-flashed Eastman 5254; avoid stacking extra black-fade sliders.",
    ),
    DPProfileSpec(
        slug="willis-the-godfather-1972",
        filename="Willis_TheGodfather_1972_65pt.cube",
        title="Willis — The Godfather (1972)",
        dp_credit="Gordon Willis (sole DP; director/staging: Francis Ford Coppola)",
        reference_work="The Godfather (1972)",
        mode="color",
        contrast=3.5,
        pivot=0.42,
        midtone_gamma=1.14,
        black_floor=0.006,
        white_ceiling=0.955,
        saturation=0.88,
        sky_darken=0.0,
        # Subtractive optical amber printer-light timing: brass/mahogany warmth with deep tobacco-black eye shadows.
        white_balance_lin=(1.00, 0.91, 0.74),
        color_matrix=(
            (0.96, 0.04, 0.00),
            (0.05, 0.91, 0.04),
            (0.03, 0.09, 0.88),
        ),
        split_shadow_rgb=(0.006, 0.001, -0.005),
        split_highlight_rgb=(0.010, 0.004, -0.010),
        optical_note="Top-lit underexposed Eastman 5254 architecture; pair with overhead directional light and level Scope framing.",
    ),
    DPProfileSpec(
        slug="almendros-days-of-heaven-1978",
        filename="Almendros_DaysOfHeaven_1978_65pt.cube",
        title="Almendros — Days of Heaven (1978)",
        dp_credit="Néstor Almendros (principal DP; additional photography: Haskell Wexler; director: Terrence Malick)",
        reference_work="Days of Heaven (1978)",
        mode="color",
        contrast=2.6,
        pivot=0.46,
        midtone_gamma=1.01,
        black_floor=0.012,
        white_ceiling=0.985,
        saturation=0.96,
        sky_darken=0.06,
        # Magic-hour golden wheatfield backlighting colliding with cool violet-blue prairie twilight shadows.
        white_balance_lin=(1.00, 0.97, 0.92),
        color_matrix=(
            (0.95, 0.04, 0.01),
            (0.04, 0.92, 0.04),
            (0.03, 0.05, 0.92),
        ),
        split_shadow_rgb=(-0.004, -0.002, 0.011),
        split_highlight_rgb=(0.013, 0.005, -0.009),
        optical_note="Magic-hour backlit Eastman 5247 study; meter for twilight horizon glow on Sirui 1.33x / Scope 2.39.",
    ),
    DPProfileSpec(
        slug="storaro-apocalypse-now-1979",
        filename="Storaro_ApocalypseNow_1979_65pt.cube",
        title="Storaro — Apocalypse Now (1979)",
        dp_credit="Vittorio Storaro (sole DP; director/staging: Francis Ford Coppola)",
        reference_work="Apocalypse Now (1979)",
        mode="color",
        contrast=3.9,
        pivot=0.44,
        midtone_gamma=1.05,
        black_floor=0.005,
        white_ceiling=0.990,
        saturation=1.12,
        sky_darken=0.10,
        # Operatic chiaroscuro: fiery napalm/amber highlights against dense humid jungle emerald-teal shadows.
        color_matrix=(
            (0.97, 0.03, 0.00),
            (0.02, 0.94, 0.04),
            (0.00, 0.09, 0.91),
        ),
        split_shadow_rgb=(-0.005, 0.009, 0.009),
        split_highlight_rgb=(0.018, 0.006, -0.014),
        optical_note="Native 2.39:1 Technovision anamorphic chiaroscuro; thrives on high-ratio fire/smoke/shadow collisions.",
    ),
    DPProfileSpec(
        slug="muller-paris-texas-1984",
        filename="Muller_ParisTexas_1984_65pt.cube",
        title="Müller — Paris, Texas (1984)",
        dp_credit="Robby Müller (sole DP; director/staging: Wim Wenders)",
        reference_work="Paris, Texas (1984)",
        mode="color",
        contrast=2.7,
        pivot=0.47,
        midtone_gamma=0.98,
        black_floor=0.013,
        white_ceiling=0.990,
        saturation=1.08,
        sky_darken=0.05,
        # Sun-baked Americana clarity with vibrant crimson/emerald-fluorescent/turquoise primary integrity.
        color_matrix=(
            (0.98, 0.01, 0.01),
            (0.01, 0.96, 0.03),
            (0.00, 0.07, 0.93),
        ),
        split_shadow_rgb=(-0.003, 0.004, 0.003),
        split_highlight_rgb=(0.005, 0.002, -0.003),
        optical_note="1.66:1 poetic Americana naturalism; preserve uncorrected fluorescent interiors on Sirui 1.33x / Scope 2.39.",
    ),
    DPProfileSpec(
        slug="ballhaus-goodfellas-1990",
        filename="Ballhaus_Goodfellas_1990_65pt.cube",
        title="Ballhaus — Goodfellas (1990)",
        dp_credit="Michael Ballhaus (sole DP; director/staging: Martin Scorsese)",
        reference_work="Goodfellas (1990)",
        mode="color",
        contrast=3.7,
        pivot=0.45,
        midtone_gamma=1.02,
        black_floor=0.006,
        white_ceiling=0.992,
        saturation=1.10,
        sky_darken=0.0,
        # Glossy New York nocturnal 35mm: rich ruby/crimson nightclub pop, clean tungsten sheen, crisp black anchor.
        color_matrix=(
            (0.98, 0.02, 0.00),
            (0.03, 0.93, 0.04),
            (0.01, 0.05, 0.94),
        ),
        split_shadow_rgb=(-0.002, -0.001, 0.004),
        split_highlight_rgb=(0.007, 0.002, -0.005),
        optical_note="Kinetic 1.85:1 35mm urban sheen translated to Sirui 1.33x / Scope 2.39 nocturnal practicals.",
    ),
    DPProfileSpec(
        slug="kaminski-saving-private-ryan-1998",
        filename="Kaminski_SavingPrivateRyan_1998_65pt.cube",
        title="Kamiński — Saving Private Ryan (1998)",
        dp_credit="Janusz Kamiński (sole DP; director/staging: Steven Spielberg)",
        reference_work="Saving Private Ryan (1998)",
        mode="color",
        contrast=3.4,
        pivot=0.46,
        midtone_gamma=1.04,
        black_floor=0.008,
        white_ceiling=0.995,
        saturation=0.54,
        sky_darken=0.0,
        # ENR / bleach-bypass silver retention: low chroma, crushed steel-olive shadows, chalky highlight bloom.
        bleach_bypass=0.38,
        white_balance_lin=(0.95, 1.00, 0.96),
        color_matrix=(
            (0.90, 0.07, 0.03),
            (0.05, 0.90, 0.05),
            (0.03, 0.09, 0.88),
        ),
        split_shadow_rgb=(-0.003, 0.003, 0.004),
        split_highlight_rgb=(0.004, 0.004, 0.001),
        optical_note="Technicolor ENR bleach-bypass print study; avoid stacking extra contrast curves downstream.",
    ),
    DPProfileSpec(
        slug="hall-road-to-perdition-2002",
        filename="Hall_RoadToPerdition_2002_65pt.cube",
        title="Hall — Road to Perdition (2002)",
        dp_credit="Conrad L. Hall (sole DP; director/staging: Sam Mendes)",
        reference_work="Road to Perdition (2002)",
        mode="color",
        contrast=3.4,
        pivot=0.44,
        midtone_gamma=1.06,
        black_floor=0.007,
        white_ceiling=0.980,
        saturation=0.80,
        sky_darken=0.08,
        # Rain-soaked Depression chiaroscuro: deep slate-blue & muted moss-green shadows, quiet warm practicals.
        white_balance_lin=(0.93, 0.98, 1.00),
        color_matrix=(
            (0.93, 0.05, 0.02),
            (0.03, 0.92, 0.05),
            (0.01, 0.07, 0.92),
        ),
        split_shadow_rgb=(-0.005, 0.002, 0.009),
        split_highlight_rgb=(0.006, 0.003, -0.004),
        optical_note="Native 2.39:1 Super 35mm moody nocturnal chiaroscuro; maps directly to Sirui 1.33x / Scope 2.39.",
    ),
    DPProfileSpec(
        slug="richardson-inglourious-basterds-2009",
        filename="Richardson_InglouriousBasterds_2009_65pt.cube",
        title="Richardson — Inglourious Basterds (2009)",
        dp_credit="Robert Richardson (sole DP; director/staging: Quentin Tarantino)",
        reference_work="Inglourious Basterds (2009)",
        mode="color",
        contrast=4.0,
        pivot=0.45,
        midtone_gamma=0.96,
        black_floor=0.005,
        white_ceiling=0.998,
        saturation=1.09,
        sky_darken=0.05,
        # Signature Richardson overhead hot-key highlight bloom, rich primaries, and authoritative black floor.
        color_matrix=(
            (0.97, 0.03, 0.00),
            (0.03, 0.93, 0.04),
            (0.01, 0.05, 0.94),
        ),
        split_shadow_rgb=(-0.003, 0.000, 0.005),
        split_highlight_rgb=(0.012, 0.007, -0.006),
        optical_note="Native 2.39:1 Panavision anamorphic; rewards bold top-keys and luminous upper-shoulder bloom.",
    ),
    DPProfileSpec(
        slug="lubezki-the-revenant-2015",
        filename="Lubezki_TheRevenant_2015_65pt.cube",
        title="Lubezki — The Revenant (2015)",
        dp_credit="Emmanuel Lubezki (sole DP; director/staging: Alejandro G. Iñárritu)",
        reference_work="The Revenant (2015)",
        mode="color",
        contrast=2.9,
        pivot=0.46,
        midtone_gamma=1.01,
        black_floor=0.009,
        white_ceiling=0.992,
        saturation=0.86,
        sky_darken=0.04,
        # Alexa 65 winter naturalism: crisp cool pine/slate twilight air, honest snow & skin neutrality.
        white_balance_lin=(0.94, 0.98, 1.00),
        color_matrix=(
            (0.94, 0.04, 0.02),
            (0.02, 0.94, 0.04),
            (0.01, 0.05, 0.94),
        ),
        split_shadow_rgb=(-0.004, 0.001, 0.006),
        split_highlight_rgb=(0.001, 0.001, 0.002),
        optical_note="Alexa 65 (2.39:1) available-light winter clarity; favor wide focal lengths on Sirui 1.33x / Scope 2.39.",
    ),
    DPProfileSpec(
        slug="deakins-blade-runner-2049-2017",
        filename="Deakins_BladeRunner2049_2017_65pt.cube",
        title="Deakins — Blade Runner 2049 (2017)",
        dp_credit="Roger Deakins (sole DP; director/staging: Denis Villeneuve)",
        reference_work="Blade Runner 2049 (2017)",
        mode="color",
        contrast=3.3,
        pivot=0.45,
        midtone_gamma=1.04,
        black_floor=0.005,
        white_ceiling=0.985,
        saturation=0.84,
        sky_darken=0.06,
        # Sculpted digital-cinema silhouettes: clean deep blacks, restrained ochre/slate atmospheric separation.
        color_matrix=(
            (0.95, 0.04, 0.01),
            (0.04, 0.91, 0.05),
            (0.01, 0.07, 0.92),
        ),
        split_shadow_rgb=(-0.003, 0.001, 0.004),
        split_highlight_rgb=(0.009, 0.004, -0.007),
        optical_note="2.39:1 Alexa XT Master Prime discipline; flag extraneous flares to preserve Deakins silhouette edges.",
    ),
    DPProfileSpec(
        slug="van-hoytema-oppenheimer-2023",
        filename="VanHoytema_Oppenheimer_2023_65pt.cube",
        title="van Hoytema — Oppenheimer (2023)",
        dp_credit="Hoyte van Hoytema (sole DP; director/staging: Christopher Nolan)",
        reference_work="Oppenheimer (2023)",
        mode="color",
        contrast=3.3,
        pivot=0.45,
        midtone_gamma=1.03,
        black_floor=0.007,
        white_ceiling=0.988,
        saturation=0.98,
        sky_darken=0.10,
        # 65mm / IMAX Kodak 5219/5207 desert warmth: tactile copper/ochre skin density with heavy shadow weight.
        white_balance_lin=(1.00, 0.97, 0.91),
        color_matrix=(
            (0.96, 0.04, 0.00),
            (0.04, 0.92, 0.04),
            (0.01, 0.06, 0.93),
        ),
        split_shadow_rgb=(-0.002, -0.001, 0.003),
        split_highlight_rgb=(0.009, 0.003, -0.007),
        optical_note="65mm / IMAX Kodak Vision3 color study (film also alternates Double-X 65mm B&W); Scope 2.39 tactile close-ups.",
    ),
    # --- Origins of Photography (1826–1867): UV/Blue-Sensitive Historical Processes ---
    DPProfileSpec(
        slug="niepce-view-from-le-gras-1826",
        filename="Niepce_LeGras_1826_65pt.cube",
        title="Niépce — View from the Window at Le Gras (1826)",
        dp_credit="Nicéphore Niépce (heliography: bitumen of Judea on pewter plate)",
        reference_work="View from the Window at Le Gras (c. 1826–1827)",
        mode="toned_mono",
        # UV/blue-hardened bitumen: red-blind, narrow metallic pewter dynamic range.
        mono_weights=(0.04, 0.24, 0.72),
        contrast=2.0,
        pivot=0.48,
        midtone_gamma=1.08,
        black_floor=0.085,
        white_ceiling=0.860,
        tone_shadow_rgb=(0.94, 0.96, 1.00),
        tone_mid_rgb=(0.96, 0.97, 0.98),
        tone_highlight_rgb=(0.97, 0.98, 1.00),
        optical_note="Heliographic pewter spectral/dynamic-range study; zero synthetic plate scratches or vignettes.",
    ),
    DPProfileSpec(
        slug="daguerre-boulevard-du-temple-1838",
        filename="Daguerre_BoulevardDuTemple_1838_65pt.cube",
        title="Daguerre — Boulevard du Temple (1838)",
        dp_credit="Louis Daguerre (early un-gilded silver-mercury daguerreotype)",
        reference_work="Boulevard du Temple (1838)",
        mode="toned_mono",
        # Pure silver-iodide UV/blue response; pre-Fizeau icy steel-silver mirror contrast.
        mono_weights=(0.03, 0.22, 0.75),
        contrast=3.4,
        pivot=0.48,
        midtone_gamma=0.96,
        black_floor=0.018,
        white_ceiling=0.985,
        tone_shadow_rgb=(0.93, 0.96, 1.02),
        tone_mid_rgb=(0.96, 0.98, 1.01),
        tone_highlight_rgb=(0.98, 0.99, 1.00),
        optical_note="1838 un-gilded silver-mercury mirror tonality; cool silver scale with pure blue-dominant halide response.",
    ),
    DPProfileSpec(
        slug="cornelius-self-portrait-1839",
        filename="Cornelius_SelfPortrait_1839_65pt.cube",
        title="Cornelius — Self-Portrait (1839)",
        dp_credit="Robert Cornelius (early American silvered-copper daguerreotype)",
        reference_work="Self-Portrait (Philadelphia, 1839)",
        mode="toned_mono",
        # Improvised outdoor 1839 silver-iodide plate: antique oxidized silver-bronze patina.
        mono_weights=(0.04, 0.24, 0.72),
        contrast=3.0,
        pivot=0.47,
        midtone_gamma=1.02,
        black_floor=0.028,
        white_ceiling=0.965,
        tone_shadow_rgb=(0.98, 0.95, 0.91),
        tone_mid_rgb=(1.01, 0.98, 0.93),
        tone_highlight_rgb=(1.00, 0.98, 0.94),
        optical_note="1839 outdoor quarter-plate daguerreotype study; subtle tarnished silver-bronze without edge vignette.",
    ),
    DPProfileSpec(
        slug="bayard-drowned-man-1840",
        filename="Bayard_DrownedMan_1840_65pt.cube",
        title="Bayard — Self-Portrait as a Drowned Man (1840)",
        dp_credit="Hippolyte Bayard (direct-positive salted paper process)",
        reference_work="Self-Portrait as a Drowned Man (1840)",
        mode="toned_mono",
        # Direct-positive bleached silver-chloride paper: lifted matte toe, cool lavender-ash/bone paper tone.
        mono_weights=(0.05, 0.28, 0.67),
        contrast=2.3,
        pivot=0.50,
        midtone_gamma=0.95,
        black_floor=0.062,
        white_ceiling=0.945,
        tone_shadow_rgb=(0.98, 0.94, 0.96),
        tone_mid_rgb=(1.00, 0.97, 0.96),
        tone_highlight_rgb=(1.00, 0.99, 0.96),
        optical_note="Direct-positive cotton-rag paper study; soft matte black absorption and pale lavender-taupe neutral tone.",
    ),
    DPProfileSpec(
        slug="talbot-the-open-door-1844",
        filename="Talbot_TheOpenDoor_1844_65pt.cube",
        title="Talbot — The Open Door (1844)",
        dp_credit="William Henry Fox Talbot (calotype paper negative / salted-paper print)",
        reference_work="The Open Door (The Pencil of Nature, 1844)",
        mode="toned_mono",
        # Calotype salted-paper print: velvety matte rag-paper shadows in warm chestnut-russet & creamy ivory.
        mono_weights=(0.05, 0.30, 0.65),
        contrast=2.6,
        pivot=0.47,
        midtone_gamma=1.04,
        black_floor=0.052,
        white_ceiling=0.955,
        tone_shadow_rgb=(1.06, 0.92, 0.80),
        tone_mid_rgb=(1.05, 0.95, 0.84),
        tone_highlight_rgb=(1.00, 0.97, 0.91),
        optical_note="Salted-paper calotype print study; warm chestnut-umber rag chemistry without fake texture overlays.",
    ),
    DPProfileSpec(
        slug="beckmann-leipzig-studio-1848",
        filename="Beckmann_LeipzigStudio_1848_65pt.cube",
        title="Beckmann — Leipzig Studio Portraits (1848)",
        dp_credit="Bertha Wehnert-Beckmann (née Beckmann; gold-toned studio daguerreotype)",
        reference_work="Leipzig Studio Daguerreotypes (c. 1848)",
        mode="toned_mono",
        # Bromine-accelerated, gold-chloride-toned German studio plate: poised champagne-silver precision.
        mono_weights=(0.06, 0.30, 0.64),
        contrast=3.3,
        pivot=0.46,
        midtone_gamma=0.99,
        black_floor=0.016,
        white_ceiling=0.982,
        tone_shadow_rgb=(0.98, 0.97, 0.96),
        tone_mid_rgb=(1.01, 0.99, 0.96),
        tone_highlight_rgb=(1.00, 0.99, 0.97),
        optical_note="Mid-19th-century Fizeau gold-toned German studio daguerreotype; poised champagne-silver portrait curve.",
    ),
    DPProfileSpec(
        slug="southworth-hawes-boston-skylight-1850",
        filename="SouthworthHawes_BostonSkylight_1850_65pt.cube",
        title="Southworth & Hawes — Boston Skylight Portraits (1850)",
        dp_credit="Albert Sands Southworth & Josiah Johnson Hawes (whole-plate skylight daguerreotype)",
        reference_work="Boston Whole-Plate Skylight Portraits (c. 1850) / Ether Operation (1847)",
        mode="toned_mono",
        # Peak whole-plate gilded daguerreotype: luminous pearlescent silver highlights & deepest gilded blacks.
        mono_weights=(0.07, 0.32, 0.61),
        contrast=3.7,
        pivot=0.45,
        midtone_gamma=1.01,
        black_floor=0.010,
        white_ceiling=0.992,
        tone_shadow_rgb=(0.97, 0.97, 0.99),
        tone_mid_rgb=(1.00, 0.99, 0.98),
        tone_highlight_rgb=(1.00, 1.00, 0.98),
        optical_note="Whole-plate (6.5x8.5\") Boston skylight daguerreotype tonality; sculptural shadow falloff, no oval vignette.",
    ),
    DPProfileSpec(
        slug="cameron-sir-john-herschel-1867",
        filename="Cameron_SirJohnHerschel_1867_65pt.cube",
        title="Cameron — Sir John Herschel (1867)",
        dp_credit="Julia Margaret Cameron (wet-plate collodion glass negative / gold-toned albumen print)",
        reference_work="Sir John Herschel (1867)",
        mode="toned_mono",
        # Wet-plate collodion blue/UV sculpture printed on gold-toned albumen: deep plum-chocolate & warm ivory.
        mono_weights=(0.06, 0.28, 0.66),
        contrast=3.8,
        pivot=0.43,
        midtone_gamma=1.07,
        black_floor=0.022,
        white_ceiling=0.965,
        tone_shadow_rgb=(1.04, 0.90, 0.88),
        tone_mid_rgb=(1.04, 0.94, 0.87),
        tone_highlight_rgb=(1.00, 0.97, 0.92),
        optical_note="Wet-plate collodion albumen chiaroscuro study; pair with fast wide-open optics rather than digital blur.",
    ),
    # --- Part III: Fine-Art Darkroom, Landscape & Cibachrome (1866–1995) ---
    DPProfileSpec(
        slug="adams-moonrise-hernandez-1941",
        filename="Adams_MoonriseHernandez_1941_65pt.cube",
        title="Adams — Moonrise, Hernandez (1941)",
        dp_credit="Ansel Adams (8x10 Zone System; Kodak Rapid Selenium-toned glossy fiber silver gelatin)",
        reference_work="Moonrise, Hernandez, New Mexico (1941)",
        mode="toned_mono",
        # Kodak Wratten No. 25 (A) deep red filter class (Kodak Pub. B-3: ~0% <=580nm, 50% @600nm, >82% >=620nm)
        # with -0.12 B / +0.12 R opponent compensation for sRGB primary crosstalk so clear blue sky drops <25%
        # while neutral clouds/grays stay exact (sum = 1.00) and warm stone/skin brighten.
        mono_weights=(1.08, 0.04, -0.12),
        contrast=4.2,
        pivot=0.45,
        midtone_gamma=1.05,
        black_floor=0.004,
        white_ceiling=0.994,
        tone_shadow_rgb=(1.01, 0.97, 1.00),
        tone_mid_rgb=(1.00, 0.99, 1.00),
        tone_highlight_rgb=(0.99, 0.99, 1.00),
        optical_note="8x10 Zone System selenium-toned silver gelatin study; Wratten #25-class deep red sky separation.",
    ),
    DPProfileSpec(
        slug="weston-pepper-no-30-1930",
        filename="Weston_PepperNo30_1930_65pt.cube",
        title="Weston — Pepper No. 30 (1930)",
        dp_credit="Edward Weston (Group f/64; 8x10 un-toned glossy contact silver gelatin)",
        reference_work="Pepper No. 30 (1930)",
        mode="mono",
        # Balanced 1930 panchromatic sheet film with expansive, sculptural Zone III–VII midtone continuity.
        mono_weights=(0.26, 0.58, 0.16),
        contrast=3.1,
        pivot=0.47,
        midtone_gamma=0.99,
        black_floor=0.009,
        white_ceiling=0.990,
        optical_note="8x10 straight contact print silver scale; prioritizes supple midtone modeling over harsh crunch.",
    ),
    DPProfileSpec(
        slug="watkins-yosemite-valley-1866",
        filename="Watkins_YosemiteValley_1866_65pt.cube",
        title="Watkins — Yosemite Valley (1866)",
        dp_credit="Carleton Watkins (18x22 mammoth-plate wet-plate collodion; gold-toned albumen print)",
        reference_work="Yosemite Valley from the Best General View (1866)",
        mode="toned_mono",
        # Blue/UV-sensitive wet collodion lifting granite mist into luminous aerial haze over warm umber albumen pines.
        mono_weights=(0.08, 0.34, 0.58),
        contrast=2.8,
        pivot=0.48,
        midtone_gamma=0.96,
        black_floor=0.030,
        white_ceiling=0.972,
        tone_shadow_rgb=(1.03, 0.93, 0.85),
        tone_mid_rgb=(1.03, 0.96, 0.89),
        tone_highlight_rgb=(1.00, 0.98, 0.93),
        optical_note="Mammoth-plate wet collodion albumen landscape; preserves atmospheric aerial haze without fake plate borders.",
    ),
    DPProfileSpec(
        slug="porter-glen-canyon-1962",
        filename="Porter_GlenCanyon_1962_65pt.cube",
        title="Porter — Glen Canyon (1962)",
        dp_credit="Eliot Porter (4x5 transparency; three-matrix Kodak Dye Transfer conservation print)",
        reference_work="The Place No One Knew: Glen Canyon (1962)",
        mode="color",
        contrast=3.0,
        pivot=0.46,
        midtone_gamma=1.02,
        black_floor=0.009,
        white_ceiling=0.986,
        saturation=1.05,
        sky_darken=0.06,
        # Kodak Dye Transfer shadow color richness: wet canyon terracotta, shaded moss green, reflected cobalt water.
        color_matrix=(
            (0.97, 0.03, 0.00),
            (0.02, 0.95, 0.03),
            (0.00, 0.06, 0.94),
        ),
        split_shadow_rgb=(-0.004, 0.001, 0.006),
        split_highlight_rgb=(0.005, 0.002, -0.004),
        optical_note="Kodak Dye Transfer intimate wilderness color; thrives in shaded canyon bounce and reflected water.",
    ),
    DPProfileSpec(
        slug="baltz-new-industrial-parks-1974",
        filename="Baltz_NewIndustrialParks_1974_65pt.cube",
        title="Baltz — New Industrial Parks (1974)",
        dp_credit="Lewis Baltz (New Topographics; 35mm Kodak Panatomic-X crisp silver gelatin)",
        reference_work="The New Industrial Parks near Irvine, California (1974)",
        mode="mono",
        # Deadpan high-acutance daylight monochrome: bright sunlit concrete facades and razor-cut shadow geometry.
        mono_weights=(0.22, 0.62, 0.16),
        contrast=3.6,
        pivot=0.50,
        midtone_gamma=0.93,
        black_floor=0.012,
        white_ceiling=0.996,
        optical_note="New Topographics high-key architectural monochrome; keep camera planes parallel and lighting clinical.",
    ),
    DPProfileSpec(
        slug="shore-uncommon-places-1974",
        filename="Shore_UncommonPlaces_1974_65pt.cube",
        title="Shore — Uncommon Places (1974)",
        dp_credit="Stephen Shore (8x10 Kodak Vericolor II daylight C-print; New Color / New Topographics)",
        reference_work="Uncommon Places (1974)",
        mode="color",
        contrast=2.5,
        pivot=0.47,
        midtone_gamma=0.97,
        black_floor=0.016,
        white_ceiling=0.992,
        saturation=0.98,
        sky_darken=0.03,
        # Open, lucid 8x10 daylight color negative: honest asphalt, crisp afternoon cyan skies, zero teal/orange gimmick.
        color_matrix=(
            (0.96, 0.03, 0.01),
            (0.02, 0.94, 0.04),
            (0.01, 0.06, 0.93),
        ),
        split_shadow_rgb=(-0.002, 0.002, 0.003),
        split_highlight_rgb=(0.003, 0.002, -0.002),
        optical_note="8x10 Vericolor II daylight lucidity; open shadow latitude for vernacular architectural landscapes.",
    ),
    DPProfileSpec(
        slug="burkett-intimations-of-paradise-1995",
        filename="Burkett_IntimationsOfParadise_1995_65pt.cube",
        title="Burkett — Intimations of Paradise (1995)",
        dp_credit="Christopher Burkett (8x10 transparency; hand-masked Cibachrome / Ilfochrome silver dye-bleach)",
        reference_work="Intimations of Paradise (1995)",
        mode="color",
        contrast=3.5,
        pivot=0.45,
        midtone_gamma=1.01,
        black_floor=0.004,
        white_ceiling=0.995,
        saturation=1.18,
        sky_darken=0.08,
        # Silver dye-bleach azo-dye purity on glossy Melinex polyester: minimal cross-talk, mirror D-max blacks.
        color_matrix=(
            (0.99, 0.01, 0.00),
            (0.00, 0.98, 0.02),
            (0.00, 0.03, 0.97),
        ),
        split_shadow_rgb=(-0.002, 0.000, 0.004),
        split_highlight_rgb=(0.004, 0.002, -0.002),
        optical_note="8x10 hand-masked Cibachrome/Ilfochrome wilderness study; pure azo-dye brilliance over deep polyester blacks.",
    ),
    DPProfileSpec(
        slug="goldin-ballad-of-sexual-dependency-1985",
        filename="Goldin_BalladOfSexualDependency_1985_65pt.cube",
        title="Goldin — Ballad of Sexual Dependency (1985)",
        dp_credit="Nan Goldin (35mm Kodachrome/Ektachrome transparency; exhibition Cibachrome / Ilfochrome print)",
        reference_work="The Ballad of Sexual Dependency (1985)",
        mode="color",
        contrast=3.8,
        pivot=0.44,
        midtone_gamma=1.03,
        black_floor=0.003,
        white_ceiling=0.993,
        saturation=1.16,
        sky_darken=0.0,
        # Nocturnal flash/tungsten Cibachrome: velvety polyester D-max blacks + warm incandescent azo-dye crimson/amber.
        white_balance_lin=(1.00, 0.95, 0.87),
        color_matrix=(
            (0.99, 0.01, 0.00),
            (0.01, 0.96, 0.03),
            (0.01, 0.05, 0.94),
        ),
        split_shadow_rgb=(-0.004, 0.002, 0.006),
        split_highlight_rgb=(0.012, 0.004, -0.008),
        optical_note="Nocturnal tungsten/flash Cibachrome exhibition print study; deep glossy polyester shadow density.",
    ),
    # --- Part III (continued): Neo-Noir & Cyberpunk 2.39:1 Scope Architects ---
    DPProfileSpec(
        slug="cronenweth-blade-runner-1982",
        filename="Cronenweth_BladeRunner_1982_65pt.cube",
        title="Cronenweth — Blade Runner (1982)",
        dp_credit="Jordan Cronenweth (Panavision C-Series anamorphic; director/staging: Ridley Scott)",
        reference_work="Blade Runner (1982)",
        mode="color",
        contrast=3.7,
        pivot=0.44,
        midtone_gamma=1.05,
        black_floor=0.008,
        white_ceiling=0.992,
        saturation=0.94,
        sky_darken=0.0,
        # High-speed Kodak 5293 tungsten in physical smoke/rain: Xenon blue-steel shafts vs warm amber practicals.
        white_balance_lin=(0.95, 0.98, 1.00),
        color_matrix=(
            (0.96, 0.03, 0.01),
            (0.02, 0.92, 0.06),
            (0.00, 0.07, 0.93),
        ),
        split_shadow_rgb=(-0.004, 0.003, 0.011),
        split_highlight_rgb=(0.010, 0.005, -0.006),
        optical_note="Native 2.39:1 Panavision anamorphic neo-noir; pairs across 35 years with #21 Deakins (2017).",
    ),
    DPProfileSpec(
        slug="wolski-dark-city-1998",
        filename="Wolski_DarkCity_1998_65pt.cube",
        title="Wolski — Dark City (1998)",
        dp_credit="Dariusz Wolski (2.39:1 gothic nocturnal neo-noir; director/staging: Alex Proyas)",
        reference_work="Dark City (1998)",
        mode="color",
        contrast=4.2,
        pivot=0.43,
        midtone_gamma=1.08,
        black_floor=0.003,
        white_ceiling=0.978,
        saturation=0.78,
        sky_darken=0.0,
        # Perpetual-night gothic chiaroscuro: tarnished sodium-brass highlights over pitch-black emerald shadows.
        white_balance_lin=(0.98, 1.00, 0.86),
        color_matrix=(
            (0.94, 0.05, 0.01),
            (0.04, 0.92, 0.04),
            (0.02, 0.11, 0.87),
        ),
        split_shadow_rgb=(-0.003, 0.004, 0.005),
        split_highlight_rgb=(0.008, 0.007, -0.009),
        optical_note="Native 2.39:1 Expressionist nocturnal Scope; anchor 70% of frame in dark architectural voids.",
    ),
    DPProfileSpec(
        slug="pope-the-matrix-1999",
        filename="Pope_TheMatrix_1999_65pt.cube",
        title="Pope — The Matrix (1999)",
        dp_credit="Bill Pope (2.39:1 Kodak Vision 500T; directors/staging: Lana & Lilly Wachowski)",
        reference_work="The Matrix (1999; theatrical / 2018 4K supervised calibration)",
        mode="color",
        contrast=3.9,
        pivot=0.45,
        midtone_gamma=1.03,
        black_floor=0.004,
        white_ceiling=0.994,
        saturation=0.84,
        sky_darken=0.0,
        # Disciplined CRT phosphor-emerald midtone/shadow bias with crisp clinical fluorescent whites & obsidian blacks.
        white_balance_lin=(0.91, 1.00, 0.92),
        color_matrix=(
            (0.91, 0.08, 0.01),
            (0.01, 0.96, 0.03),
            (0.01, 0.10, 0.89),
        ),
        split_shadow_rgb=(-0.004, 0.011, 0.002),
        split_highlight_rgb=(0.001, 0.004, 0.001),
        optical_note="Native 2.39:1 Scope; matches Pope's restrained theatrical/4K phosphor balance, not the 2004 DVD green wash.",
    ),
    DPProfileSpec(
        slug="miranda-tron-legacy-2010",
        filename="Miranda_TronLegacy_2010_65pt.cube",
        title="Miranda — Tron: Legacy (2010)",
        dp_credit="Claudio Miranda (Sony F35 digital 2.39:1; director/staging: Joseph Kosinski)",
        reference_work="Tron: Legacy (2010)",
        mode="color",
        contrast=4.0,
        pivot=0.44,
        midtone_gamma=1.06,
        black_floor=0.002,
        white_ceiling=0.998,
        saturation=0.92,
        sky_darken=0.0,
        # Grainless obsidian architectural noir: surgical ice-cyan practical LEDs & clean amber-orange accents.
        white_balance_lin=(0.93, 0.98, 1.00),
        color_matrix=(
            (0.98, 0.02, 0.00),
            (0.00, 0.92, 0.08),
            (0.00, 0.06, 0.94),
        ),
        split_shadow_rgb=(-0.002, 0.001, 0.006),
        split_highlight_rgb=(-0.002, 0.004, 0.008),
        optical_note="Native 2.39:1 clean specular digital tech-noir; pairs with reflective night glass and practical LED lines.",
    ),
    # --- Historical Process Completions (1843–1907) & Street/Reportage (1932–1980) ---
    DPProfileSpec(
        slug="atkins-british-algae-cyanotype-1843",
        filename="Atkins_BritishAlgaeCyanotype_1843_65pt.cube",
        title="Atkins — British Algae Cyanotype (1843)",
        dp_credit="Anna Atkins (cyanotype: ferric ammonium citrate & potassium ferricyanide; invented by Sir John Herschel, 1842)",
        reference_work="Photographs of British Algae: Cyanotype Impressions (1843)",
        mode="toned_mono",
        # UV/blue iron-salt spectral sensitivity rendered in matte Prussian blue on cotton watercolor rag.
        mono_weights=(0.03, 0.25, 0.72),
        contrast=3.1,
        pivot=0.47,
        midtone_gamma=1.02,
        black_floor=0.090,
        white_ceiling=0.955,
        tone_shadow_rgb=(0.28, 0.95, 2.15),
        tone_mid_rgb=(0.36, 0.88, 1.40),
        tone_highlight_rgb=(1.00, 0.99, 0.96),
        optical_note="Iron-salt Prussian-blue cyanotype chemistry on matte cotton rag; zero fake brush borders or textures.",
    ),
    DPProfileSpec(
        slug="davison-the-onion-field-1890",
        filename="Davison_TheOnionField_1890_65pt.cube",
        title="Davison — The Onion Field (1890)",
        dp_credit="George Davison (lensless pinhole camera; 1890s orthochromatic dry plate on rough matte paper)",
        reference_work="The Onion Field (1890)",
        mode="toned_mono",
        # 1890s orthochromatic sensitivity + gentle Schwarzschild long-exposure reciprocity highlight compression.
        mono_weights=(0.12, 0.50, 0.38),
        contrast=2.2,
        pivot=0.49,
        midtone_gamma=0.95,
        black_floor=0.048,
        white_ceiling=0.950,
        tone_shadow_rgb=(1.01, 0.98, 0.94),
        tone_mid_rgb=(1.01, 0.99, 0.95),
        tone_highlight_rgb=(1.00, 0.99, 0.95),
        optical_note="Lensless pinhole Schwarzschild reciprocity curve; pair with a real pinhole optic, never digital blur/vignette.",
    ),
    DPProfileSpec(
        slug="stieglitz-winter-fifth-avenue-1893",
        filename="Stieglitz_WinterFifthAvenue_1893_65pt.cube",
        title="Stieglitz — Winter, Fifth Avenue (1893)",
        dp_credit="Alfred Stieglitz (hand-coated platinum / palladium platinotype on matte cotton rag)",
        reference_work="Winter — Fifth Avenue (1893)",
        mode="toned_mono",
        # Longest, most luminous matte platinum/palladium midtone scale: open velvety charcoal floor & warm ivory rag.
        mono_weights=(0.24, 0.58, 0.18),
        contrast=2.4,
        pivot=0.48,
        midtone_gamma=0.97,
        black_floor=0.045,
        white_ceiling=0.970,
        tone_shadow_rgb=(1.01, 0.99, 0.96),
        tone_mid_rgb=(1.01, 0.99, 0.96),
        tone_highlight_rgb=(1.00, 0.99, 0.96),
        optical_note="Platinum/palladium matte cotton-rag scale; keep blacks open rather than crushing to glossy gelatin D-max.",
    ),
    DPProfileSpec(
        slug="lumiere-autochrome-1907",
        filename="Lumiere_Autochrome_1907_65pt.cube",
        title="Lumière — Autochrome (1907)",
        dp_credit="Auguste & Louis Lumière (Autochrome Lumière: additive dyed potato-starch color mosaic on glass)",
        reference_work="Autochrome Lumière (1907)",
        mode="color",
        contrast=2.3,
        pivot=0.48,
        midtone_gamma=0.98,
        black_floor=0.035,
        white_ceiling=0.955,
        saturation=0.76,
        sky_darken=0.0,
        # Additive red-orange/green/violet-blue starch-grain transmittance: Impressionist dusty rose, sage, and warm ivory.
        white_balance_lin=(1.00, 0.96, 0.87),
        color_matrix=(
            (0.88, 0.09, 0.03),
            (0.08, 0.85, 0.07),
            (0.05, 0.10, 0.85),
        ),
        split_shadow_rgb=(0.005, 0.002, -0.004),
        split_highlight_rgb=(0.011, 0.006, -0.008),
        optical_note="First practical color process (1907); additive starch-filter spectral transmittance with zero fake grain.",
    ),
    DPProfileSpec(
        slug="cartier-bresson-gare-saint-lazare-1932",
        filename="CartierBresson_GareSaintLazare_1932_65pt.cube",
        title="Cartier-Bresson — Gare Saint-Lazare (1932)",
        dp_credit="Henri Cartier-Bresson (35mm Leica rangefinder; uncropped European reportage silver gelatin)",
        reference_work="Behind the Gare Saint-Lazare (1932)",
        mode="mono",
        # Balanced, honest European 35mm reportage panchromatic silver: clean midtones, grounded blacks, zero theatrics.
        mono_weights=(0.26, 0.56, 0.18),
        contrast=3.3,
        pivot=0.46,
        midtone_gamma=1.00,
        black_floor=0.012,
        white_ceiling=0.990,
        optical_note="European 35mm Leica street reportage monochrome; honest available-light midtone geometry.",
    ),
    DPProfileSpec(
        slug="moriyama-stray-dog-misawa-1971",
        filename="Moriyama_StrayDogMisawa_1971_65pt.cube",
        title="Moriyama — Stray Dog, Misawa (1971)",
        dp_credit="Daido Moriyama (Japanese Provoke / Are-Bure-Boke; pushed high-contrast 35mm silver print)",
        reference_work="Stray Dog, Misawa (1971)",
        mode="mono",
        # Scorched Provoke-era pushed film print slope: neutral panchromatic weights with steep normalized
        # logistic S-curve (20%->3.2%, 50%->50.0%, 80%->96.8%) crushing deep shadows and pushing bright
        # highlights while preserving smooth midtone texture (no grain/blur/vignette).
        mono_weights=(0.28, 0.54, 0.18),
        contrast=11.0,
        pivot=0.50,
        midtone_gamma=1.00,
        black_floor=0.000,
        white_ceiling=1.000,
        optical_note="Japanese Provoke high-contrast street print curve; grain and motion belong in camera, not LUT overlays.",
    ),
    DPProfileSpec(
        slug="gruyaert-made-in-belgium-1980",
        filename="Gruyaert_MadeInBelgium_1980_65pt.cube",
        title="Gruyaert — Made in Belgium (1980)",
        dp_credit="Harry Gruyaert (European Magnum color street photography; 35mm Kodachrome 64)",
        reference_work="Made in Belgium (1980)",
        mode="color",
        contrast=3.6,
        pivot=0.45,
        midtone_gamma=1.03,
        black_floor=0.005,
        white_ceiling=0.990,
        saturation=1.10,
        sky_darken=0.07,
        # European Kodachrome 64 street color: deep architectural shadow anchors slicing bold crimson, ochre, and cobalt.
        color_matrix=(
            (0.98, 0.02, 0.00),
            (0.02, 0.94, 0.04),
            (0.00, 0.05, 0.95),
        ),
        split_shadow_rgb=(-0.003, 0.000, 0.005),
        split_highlight_rgb=(0.007, 0.003, -0.005),
        optical_note="European Magnum Kodachrome 64 street discipline; rewards raking light and deep shadow geometry.",
    ),
    DPProfileSpec(
        slug="manray-miller-solarization-1930",
        filename="ManRayMiller_Solarization_1930_65pt.cube",
        title="Man Ray & Lee Miller — Solarization (c. 1930)",
        dp_credit="Man Ray & Lee Miller (Sabattier effect / pseudo-solarized gelatin silver darkroom print)",
        reference_work="Solarized gelatin silver portraits (c. 1929–1933)",
        mode="mono",
        # Neutral panchromatic weights with smooth cubic highlight reversal (Sabattier tonal reversal only;
        # per-pixel LUT cannot synthesize spatial Mackie lines; pure white folds to ~25%, not black).
        mono_weights=(0.30, 0.59, 0.11),
        contrast=3.2,
        pivot=0.46,
        midtone_gamma=1.0,
        black_floor=0.020,
        white_ceiling=0.985,
        reversal_start=0.55,
        reversal_full=1.00,
        reversal_depth=0.75,
        optical_note="Sabattier tonal reversal only; a per-pixel LUT cannot synthesize spatial Mackie lines.",
    ),
    DPProfileSpec(
        slug="wood-infrared-landscapes-1910",
        filename="Wood_InfraredLandscapes_1910_65pt.cube",
        title="Wood — Infrared Landscapes (1910)",
        dp_credit="Robert W. Wood (early infrared landscape photography; the Wood effect)",
        reference_work="Infrared landscape photographs (published 1910)",
        mode="mono",
        # Red-weighted base darkens blue sky; the foliage estimate lifts green to simulate the Wood effect.
        mono_weights=(1.00, 0.25, -0.25),
        ir_gain=9.0,
        contrast=3.4,
        pivot=0.46,
        midtone_gamma=1.0,
        black_floor=0.020,
        white_ceiling=0.985,
        optical_note="Simulated infrared: visible RGB holds no infrared data, so any green object glows.",
    ),
    DPProfileSpec(
        slug="mosse-infra-2011",
        filename="Mosse_Infra_2011_65pt.cube",
        title="Mosse — Infra (2011)",
        dp_credit="Richard Mosse (Kodak Aerochrome color-infrared film)",
        reference_work="Infra (eastern Congo series, 2011)",
        mode="false_color",
        # Estimated infrared -> red, visible red -> green, visible green -> blue (color-infrared film layout).
        mono_weights=(1.00, 0.25, -0.25),
        ir_gain=8.0,
        ir_green_row=(0.85, 0.15, 0.0),
        ir_blue_row=(0.0, 0.85, 0.15),
        saturation=0.92,
        contrast=2.8,
        pivot=0.46,
        midtone_gamma=0.97,
        black_floor=0.015,
        white_ceiling=0.985,
        optical_note="Simulated color infrared: visible RGB holds no infrared data, so any green object turns pink.",
    ),
    DPProfileSpec(
        slug="hale-solar-h-alpha-1908",
        filename="Hale_SolarHAlpha_1908_65pt.cube",
        title="Hale — Solar Hydrogen-Alpha (1908)",
        dp_credit="George Ellery Hale (solar spectroheliograph, Mount Wilson)",
        reference_work="Hydrogen-alpha spectroheliograms (1908), with modern gold false color",
        mode="toned_mono",
        # Red-weighted mono, contrast centered on the solar disk tone, amber-to-gold false color.
        mono_weights=(0.70, 0.25, 0.05),
        tone_shadow_rgb=(1.35, 0.80, 0.15),
        tone_mid_rgb=(1.24, 0.93, 0.32),
        tone_highlight_rgb=(1.00, 0.82, 0.38),
        contrast=5.0,
        pivot=0.52,
        midtone_gamma=1.0,
        black_floor=0.0,
        white_ceiling=1.0,
        optical_note="Gold is a modern display convention; a LUT cannot isolate the 656.28 nm line.",
    ),
    DPProfileSpec(
        slug="hester-scowen-pillars-of-creation-1995",
        filename="HesterScowen_PillarsOfCreation_1995_65pt.cube",
        title="Hester & Scowen — Pillars of Creation (1995)",
        dp_credit="Jeff Hester & Paul Scowen (Hubble WFPC2; sulfur/hydrogen/oxygen narrowband palette)",
        reference_work="Eagle Nebula (M16), Hubble Space Telescope (1995)",
        mode="color",
        # Broadband look-alike of a processed SHO image. Faint reds -> olive, mid reds -> gold,
        # bright reds -> peach, greens/teals -> muted teal-blue. Neutrals unchanged.
        palette_warm_stops=(
            (0.00, (0.62, 0.56, 0.16)),
            (0.30, (0.74, 0.60, 0.16)),
            (0.55, (0.98, 0.66, 0.22)),
            (0.80, (1.00, 0.66, 0.40)),
            (1.00, (1.00, 0.74, 0.52)),
        ),
        palette_teal_rgb=(0.12, 0.52, 0.66),
        palette_blue_rgb=(0.34, 0.62, 0.95),
        saturation=1.12,
        contrast=2.6,
        pivot=0.43,
        midtone_gamma=1.0,
        black_floor=0.010,
        white_ceiling=0.990,
        optical_note="Simulated SHO palette: broadband RGB cannot separate sulfur from hydrogen emission.",
    ),
    DPProfileSpec(
        slug="hubble-heritage-horsehead-infrared-2013",
        filename="HubbleHeritage_HorseheadInfrared_2013_65pt.cube",
        title="Hubble Heritage — Horsehead IR (2013)",
        dp_credit="Hubble Heritage Team (Hubble WFC3/IR; two-filter infrared composite)",
        reference_work="Horsehead Nebula (Barnard 33), Hubble Space Telescope (2013)",
        mode="color",
        # Palette of the published infrared composite. Faint reds -> rust, mid reds -> pale copper,
        # bright reds -> silver-blue, greens/teals and blues -> cool blue. Neutrals unchanged.
        palette_warm_stops=(
            (0.00, (0.70, 0.20, 0.12)),
            (0.35, (0.78, 0.28, 0.19)),
            (0.58, (0.86, 0.52, 0.42)),
            (0.80, (0.80, 0.82, 0.86)),
            (1.00, (0.80, 0.92, 1.00)),
        ),
        palette_teal_rgb=(0.20, 0.62, 0.88),
        palette_blue_rgb=(0.34, 0.62, 0.95),
        saturation=1.05,
        contrast=2.6,
        pivot=0.43,
        midtone_gamma=1.0,
        black_floor=0.010,
        white_ceiling=0.990,
        optical_note="Palette study only: visible RGB holds no infrared data and dust stays opaque.",
    ),
)


def srgb_to_linear(x: np.ndarray) -> np.ndarray:
    """IEC 61966-2-1 sRGB EOTF (display-referred [0, 1] -> linear light)."""
    x = np.clip(x, 0.0, 1.0)
    return np.where(x <= 0.04045, x / 12.92, np.power((x + 0.055) / 1.055, 2.4))


def linear_to_srgb(x: np.ndarray) -> np.ndarray:
    """IEC 61966-2-1 inverse EOTF (linear light -> sRGB [0, 1])."""
    x = np.clip(x, 0.0, 1.0)
    return np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(x, 1.0 / 2.4) - 0.055)


def filmic_s_curve(
    x: np.ndarray,
    contrast: float,
    pivot: float,
    midtone_gamma: float,
    black_floor: float,
    white_ceiling: float,
) -> np.ndarray:
    """Smooth C-infinity normalized logistic tone curve with photographic toe and shoulder."""
    x = np.clip(x, 0.0, 1.0)
    if midtone_gamma != 1.0:
        x = np.power(x, midtone_gamma)

    if contrast > 0.0:
        sig_x = 1.0 / (1.0 + np.exp(-contrast * (x - pivot)))
        sig_0 = 1.0 / (1.0 + np.exp(-contrast * (0.0 - pivot)))
        sig_1 = 1.0 / (1.0 + np.exp(-contrast * (1.0 - pivot)))
        y = (sig_x - sig_0) / (sig_1 - sig_0)
    else:
        y = x

    return black_floor + (white_ceiling - black_floor) * y


def smoothstep(lo: float, hi: float, x: np.ndarray) -> np.ndarray:
    """Cubic smoothstep from 0 at lo to 1 at hi."""
    t = np.clip((x - lo) / (hi - lo), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def monotone_interp(x: np.ndarray, xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
    """Smooth monotone cubic (Fritsch-Carlson/PCHIP) interpolation without overshoot; ys is (n, k)."""
    h = np.diff(xs)[:, np.newaxis]
    d = np.diff(ys, axis=0) / h
    m = np.zeros_like(ys)
    w1, w2 = 2.0 * h[1:] + h[:-1], h[1:] + 2.0 * h[:-1]
    same = d[:-1] * d[1:] > 0.0
    safe0, safe1 = np.where(same, d[:-1], 1.0), np.where(same, d[1:], 1.0)
    m[1:-1] = np.where(same, (w1 + w2) / (w1 / safe0 + w2 / safe1), 0.0)
    for end, d0, d1, h0, h1 in ((0, d[0], d[1], h[0], h[1]), (-1, d[-1], d[-2], h[-1], h[-2])):
        e = ((2.0 * h0 + h1) * d0 - h0 * d1) / (h0 + h1)
        e = np.where(np.sign(e) != np.sign(d0), 0.0, e)
        m[end] = np.where((np.sign(d0) != np.sign(d1)) & (np.abs(e) > 3.0 * np.abs(d0)), 3.0 * d0, e)
    i = np.clip(np.searchsorted(xs, x, side="right") - 1, 0, len(xs) - 2)
    hi = h[i]
    t = ((x - xs[i]) / hi[..., 0])[..., np.newaxis]
    return (
        (1.0 + 2.0 * t) * (1.0 - t) ** 2 * ys[i]
        + t * (1.0 - t) ** 2 * hi * m[i]
        + t**2 * (3.0 - 2.0 * t) * ys[i + 1]
        + t**2 * (t - 1.0) * hi * m[i + 1]
    )


def remap_palette(rgb: np.ndarray, spec: DPProfileSpec) -> np.ndarray:
    """Split each display-RGB color into gray + warm or cool color, and recolor only the color part."""
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    cool_mean = (g + b) / 2.0
    gray = np.minimum(r, cool_mean)[..., np.newaxis]
    warm = np.clip(r - cool_mean, 0.0, None)[..., np.newaxis]
    cool = np.clip(cool_mean - r, 0.0, None)[..., np.newaxis]
    levels = np.array([stop[0] for stop in spec.palette_warm_stops], dtype=np.float64)
    colors = np.array([stop[1] for stop in spec.palette_warm_stops], dtype=np.float64)
    blueness = smoothstep(-0.05, 0.35, b - g)[..., np.newaxis]  # keeps blue stars blue
    cool_color = (1.0 - blueness) * np.asarray(spec.palette_teal_rgb) + blueness * np.asarray(spec.palette_blue_rgb)
    out = gray + spec.saturation * (warm * monotone_interp(r, levels, colors) + cool * cool_color)
    # Scale down instead of clipping, so bright colors keep their hue.
    return out / np.maximum(out.max(axis=-1, keepdims=True), 1.0)


def evaluate_palette(rgb: np.ndarray, spec: DPProfileSpec) -> np.ndarray:
    """Palette remap followed by the tone curve, for any array of display RGB colors."""
    out = filmic_s_curve(
        remap_palette(rgb, spec),
        contrast=spec.contrast,
        pivot=spec.pivot,
        midtone_gamma=spec.midtone_gamma,
        black_floor=spec.black_floor,
        white_ceiling=spec.white_ceiling,
    )
    return np.clip(out, 0.0, 1.0)


def palette_primaries(spec: DPProfileSpec) -> np.ndarray:
    """Expected outputs for pure red, green and blue, computed without the 3D lattice."""
    return evaluate_palette(np.eye(3), spec)


def estimate_infrared(
    rgb_lin: np.ndarray,
    weights: tuple[float, float, float],
    gain: float,
) -> np.ndarray:
    """Guess a near-infrared luminance from visible RGB (linear light).

    Visible RGB holds no infrared data. Green and yellow-green pixels are treated as foliage and
    lifted; everything else keeps the weighted base. Neutral grays are unchanged.
    """
    r, g, b = rgb_lin[..., 0], rgb_lin[..., 1], rgb_lin[..., 2]
    denom = g + 0.015  # tapers the mask to zero in deep shadow
    mask = smoothstep(0.0, 0.60, (g - 0.5 * r - 0.5 * b) / denom) * smoothstep(0.0, 0.70, (g - b) / denom)
    base = np.clip(np.tensordot(rgb_lin, np.asarray(weights, dtype=np.float64), axes=([-1], [0])), 0.0, 1.0)
    leaf = np.maximum(1.0 - np.exp(-gain * g), base)
    return base + (leaf - base) * mask


def build_lattice(size: int) -> np.ndarray:
    """Build a 3D RGB lattice in Adobe .cube canonical order (R fastest, G middle, B slowest)."""
    grid = np.linspace(0.0, 1.0, size, dtype=np.float64)
    # With indexing="ij", axis 0 is slowest (B), axis 1 is middle (G), axis 2 is fastest (R).
    b, g, r = np.meshgrid(grid, grid, grid, indexing="ij")
    return np.stack([r, g, b], axis=-1)


def evaluate_profile(spec: DPProfileSpec) -> np.ndarray:
    """Evaluate a DPProfileSpec across its 3D RGB cube and return (size, size, size, 3) float64."""
    rgb = build_lattice(spec.size)
    rgb_lin = srgb_to_linear(rgb)

    if spec.mode in ("mono", "toned_mono"):
        weights = np.asarray(spec.mono_weights, dtype=np.float64)
        if not np.isclose(weights.sum(), 1.0, atol=1e-6):
            raise ValueError(f"{spec.slug}: mono_weights must sum to 1.0, got {weights.sum()}")
        if spec.ir_gain > 0.0:
            y_lin = estimate_infrared(rgb_lin, spec.mono_weights, spec.ir_gain)
        else:
            y_lin = np.tensordot(rgb_lin, weights, axes=([-1], [0]))
        y_srgb = linear_to_srgb(y_lin)
        y_curved = filmic_s_curve(
            y_srgb,
            contrast=spec.contrast,
            pivot=spec.pivot,
            midtone_gamma=spec.midtone_gamma,
            black_floor=spec.black_floor,
            white_ceiling=spec.white_ceiling,
        )
        if spec.reversal_depth > 0.0:
            # Optional Sabattier / pseudo-solarization highlight reversal:
            # after the normal filmic curve, multiply by (1 - depth * smoothstep(start, full, L)).
            span = max(spec.reversal_full - spec.reversal_start, 1e-6)
            t_rev = np.clip((y_curved - spec.reversal_start) / span, 0.0, 1.0)
            smooth = t_rev * t_rev * (3.0 - 2.0 * t_rev)
            y_curved = y_curved * (1.0 - spec.reversal_depth * smooth)
        if spec.mode == "mono":
            out = np.stack([y_curved, y_curved, y_curved], axis=-1)
            return np.clip(out, 0.0, 1.0)

        # Smooth quadratic Bernstein 3-stop substrate/chemistry toning ramp (preserves monotonic luma).
        t = np.clip(y_curved, 0.0, 1.0)[..., np.newaxis]
        s_tint = np.asarray(spec.tone_shadow_rgb, dtype=np.float64)
        m_tint = np.asarray(spec.tone_mid_rgb, dtype=np.float64)
        h_tint = np.asarray(spec.tone_highlight_rgb, dtype=np.float64)
        tint = ((1.0 - t) ** 2) * s_tint + 2.0 * t * (1.0 - t) * m_tint + (t ** 2) * h_tint
        return np.clip(t * tint, 0.0, 1.0)

    if spec.mode == "color" and spec.palette_warm_stops:
        return evaluate_palette(rgb, spec)

    if spec.mode == "color":
        # 0a. Physical pre-flashing (uniform linear base exposure before tone curve).
        if any(v > 0.0 for v in spec.flash_rgb_lin):
            flash = np.asarray(spec.flash_rgb_lin, dtype=np.float64)
            rgb_lin = np.clip(rgb_lin * (1.0 - flash) + flash, 0.0, 1.0)

        # 0b. Subtractive optical printer-light timing in linear light.
        if spec.white_balance_lin != (1.0, 1.0, 1.0):
            wb = np.asarray(spec.white_balance_lin, dtype=np.float64)
            rgb_lin = np.clip(rgb_lin * wb, 0.0, 1.0)

        # 1. Selective blue-sky luminance deepening (zero shift on neutral gray axis).
        r_lin, g_lin, b_lin = rgb_lin[..., 0], rgb_lin[..., 1], rgb_lin[..., 2]
        if spec.sky_darken > 0.0:
            b_excess = np.clip(b_lin - np.maximum(r_lin, g_lin), 0.0, 1.0)
            sky_mask = b_excess / (b_lin + 1e-4)
            # Taper softly in deep shadows so dark neutral tones remain clean.
            sky_weight = sky_mask * np.clip(b_lin / 0.15, 0.0, 1.0)
            rgb_lin = rgb_lin * (1.0 - spec.sky_darken * sky_weight)[..., np.newaxis]

        # 2. Row-normalized filmic color cross-talk matrix.
        matrix = np.asarray(spec.color_matrix, dtype=np.float64)
        rgb_lin = np.clip(np.einsum("...j,ij->...i", rgb_lin, matrix), 0.0, 1.0)

        # 3. Linear luminance-anchored saturation restraint.
        rec709 = np.array([0.2126, 0.7152, 0.0722], dtype=np.float64)
        y_lin = np.tensordot(rgb_lin, rec709, axes=([-1], [0]))[..., np.newaxis]
        rgb_lin = np.clip(y_lin + spec.saturation * (rgb_lin - y_lin), 0.0, 1.0)

        # 4. Blend luminance-preserving and per-channel filmic S-curve for natural highlight roll-off.
        rgb_s = linear_to_srgb(rgb_lin)
        per_channel = filmic_s_curve(
            rgb_s,
            contrast=spec.contrast,
            pivot=spec.pivot,
            midtone_gamma=spec.midtone_gamma,
            black_floor=spec.black_floor,
            white_ceiling=spec.white_ceiling,
        )
        y_s = linear_to_srgb(y_lin[..., 0])
        y_curved = filmic_s_curve(
            y_s,
            contrast=spec.contrast,
            pivot=spec.pivot,
            midtone_gamma=spec.midtone_gamma,
            black_floor=spec.black_floor,
            white_ceiling=spec.white_ceiling,
        )
        scale = np.where(y_s > 1e-6, y_curved / np.maximum(y_s, 1e-6), 1.0)[..., np.newaxis]
        luma_preserved = np.clip(rgb_s * scale, 0.0, 1.0)
        # Keep true black anchored at black_floor when y_s == 0.
        luma_preserved = np.where(
            (y_s <= 1e-6)[..., np.newaxis],
            spec.black_floor,
            luma_preserved,
        )
        out = 0.55 * luma_preserved + 0.45 * per_channel

        # 5. Optional ENR / bleach-bypass silver-retention overlay blend.
        if spec.bleach_bypass > 0.0:
            silver_y = 0.2126 * out[..., 0] + 0.7152 * out[..., 1] + 0.0722 * out[..., 2]
            silver_hc = filmic_s_curve(
                silver_y,
                contrast=5.2,
                pivot=0.48,
                midtone_gamma=1.0,
                black_floor=0.0,
                white_ceiling=1.0,
            )[..., np.newaxis]
            overlay = np.where(
                out < 0.5,
                2.0 * out * silver_hc,
                1.0 - 2.0 * (1.0 - out) * (1.0 - silver_hc),
            )
            out = (1.0 - spec.bleach_bypass) * out + spec.bleach_bypass * overlay

        # 6. Subtle photochemical print split-tone (vanishes at pure white and mid-neutral).
        shadow_w = np.power(1.0 - y_s, 3.0)[..., np.newaxis]
        highlight_w = (np.power(y_s, 2.0) * (1.0 - y_s) * 4.0)[..., np.newaxis]
        out = (
            out
            + shadow_w * np.asarray(spec.split_shadow_rgb, dtype=np.float64)
            + highlight_w * np.asarray(spec.split_highlight_rgb, dtype=np.float64)
        )
        return np.clip(out, 0.0, 1.0)

    if spec.mode == "false_color":
        # Color-infrared film layout: infrared -> red, visible red -> green, visible green -> blue.
        ir = estimate_infrared(rgb_lin, spec.mono_weights, spec.ir_gain)
        green = np.tensordot(rgb_lin, np.asarray(spec.ir_green_row, dtype=np.float64), axes=([-1], [0]))
        blue = np.tensordot(rgb_lin, np.asarray(spec.ir_blue_row, dtype=np.float64), axes=([-1], [0]))
        shifted = np.stack([ir, green, blue], axis=-1)
        rec709 = np.array([0.2126, 0.7152, 0.0722], dtype=np.float64)
        y_lin = np.tensordot(shifted, rec709, axes=([-1], [0]))[..., np.newaxis]
        shifted = np.clip(y_lin + spec.saturation * (shifted - y_lin), 0.0, 1.0)
        out = filmic_s_curve(
            linear_to_srgb(shifted),
            contrast=spec.contrast,
            pivot=spec.pivot,
            midtone_gamma=spec.midtone_gamma,
            black_floor=spec.black_floor,
            white_ceiling=spec.white_ceiling,
        )
        return np.clip(out, 0.0, 1.0)

    raise ValueError(f"Unsupported profile mode: {spec.mode}")


def write_cube(spec: DPProfileSpec, out_dir: Path = LUTS_DIR) -> Path:
    """Generate and write a spec-compliant .cube 3D LUT file."""
    lut = evaluate_profile(spec)
    rows = lut.reshape(-1, 3)
    out_path = out_dir / spec.filename
    out_path.parent.mkdir(parents=True, exist_ok=True)

    header_lines = [
        f"# Masters — Anamorphic & CinemaScope Profiles",
        f"# Credit: {spec.dp_credit}",
        f"# Reference: {spec.reference_work}",
        f"# Mode: {spec.mode} | No baked vignette | R-fastest 3D lattice",
    ]
    if spec.optical_note:
        header_lines.append(f"# Optical note: {spec.optical_note}")
    header_lines.extend(
        [
            f'TITLE "{spec.title}"',
            f"LUT_3D_SIZE {spec.size}",
            "DOMAIN_MIN 0.0 0.0 0.0",
            "DOMAIN_MAX 1.0 1.0 1.0",
        ]
    )

    with out_path.open("w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(header_lines) + "\n")
        np.savetxt(f, rows, fmt="%.6f %.6f %.6f")

    return out_path


def verify_cube(path: Path, expected_spec: DPProfileSpec | None = None) -> tuple[bool, list[str], dict[str, object]]:
    """Strictly validate a .cube 3D LUT file.

    Checks:
    - File exists & UTF-8 readable
    - Required headers (TITLE, LUT_3D_SIZE, DOMAIN_MIN, DOMAIN_MAX) without duplicates
    - Exact row count == LUT_3D_SIZE**3 (274,625 for 65pt)
    - No NaN or Inf values
    - All RGB outputs within [DOMAIN_MIN, DOMAIN_MAX]
    - Monotonic neutral diagonal (no tone inversion)
    - Axis-ordering sanity check (R-fastest, G-middle, B-slowest) and mono neutrality check
    """
    errors: list[str] = []
    meta: dict[str, object] = {}

    if not path.is_file():
        return False, [f"File does not exist: {path}"], meta

    title: str | None = None
    lut_size: int | None = None
    domain_min: np.ndarray | None = None
    domain_max: np.ndarray | None = None
    data_lines: list[str] = []

    with path.open("r", encoding="utf-8") as f:
        for line_no, raw in enumerate(f, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue

            if line.startswith("TITLE"):
                if title is not None:
                    errors.append(f"Line {line_no}: duplicate TITLE header")
                parts = line.split(None, 1)
                if len(parts) < 2 or not (parts[1].startswith('"') and parts[1].endswith('"')):
                    errors.append(f"Line {line_no}: malformed TITLE header: {line}")
                else:
                    title = parts[1][1:-1]
                continue

            if line.startswith("LUT_3D_SIZE"):
                if lut_size is not None:
                    errors.append(f"Line {line_no}: duplicate LUT_3D_SIZE header")
                parts = line.split()
                if len(parts) != 2:
                    errors.append(f"Line {line_no}: malformed LUT_3D_SIZE: {line}")
                else:
                    try:
                        lut_size = int(parts[1])
                    except ValueError:
                        errors.append(f"Line {line_no}: non-integer LUT_3D_SIZE: {parts[1]}")
                continue

            if line.startswith("DOMAIN_MIN"):
                if domain_min is not None:
                    errors.append(f"Line {line_no}: duplicate DOMAIN_MIN header")
                parts = line.split()
                if len(parts) != 4:
                    errors.append(f"Line {line_no}: malformed DOMAIN_MIN: {line}")
                else:
                    try:
                        domain_min = np.array([float(v) for v in parts[1:]], dtype=np.float64)
                    except ValueError:
                        errors.append(f"Line {line_no}: non-float DOMAIN_MIN: {line}")
                continue

            if line.startswith("DOMAIN_MAX"):
                if domain_max is not None:
                    errors.append(f"Line {line_no}: duplicate DOMAIN_MAX header")
                parts = line.split()
                if len(parts) != 4:
                    errors.append(f"Line {line_no}: malformed DOMAIN_MAX: {line}")
                else:
                    try:
                        domain_max = np.array([float(v) for v in parts[1:]], dtype=np.float64)
                    except ValueError:
                        errors.append(f"Line {line_no}: non-float DOMAIN_MAX: {line}")
                continue

            data_lines.append(line)

    if not title:
        errors.append("Missing or empty TITLE header")
    if lut_size is None:
        errors.append("Missing LUT_3D_SIZE header")
    if domain_min is None:
        errors.append("Missing DOMAIN_MIN header")
    if domain_max is None:
        errors.append("Missing DOMAIN_MAX header")

    if expected_spec is not None:
        if title is not None and title != expected_spec.title:
            errors.append(f'TITLE mismatch: got "{title}", expected "{expected_spec.title}"')
        if lut_size is not None and lut_size != expected_spec.size:
            errors.append(f"LUT_3D_SIZE mismatch: got {lut_size}, expected {expected_spec.size}")

    if domain_min is not None and domain_max is not None:
        if not (np.all(np.isfinite(domain_min)) and np.all(np.isfinite(domain_max))):
            errors.append("DOMAIN_MIN/DOMAIN_MAX contain non-finite values")
        elif not np.all(domain_min < domain_max):
            errors.append(f"DOMAIN_MIN {domain_min.tolist()} must be strictly < DOMAIN_MAX {domain_max.tolist()}")

    expected_rows = (lut_size ** 3) if lut_size is not None else (DEFAULT_LUT_SIZE ** 3)
    if len(data_lines) != expected_rows:
        errors.append(f"Row count mismatch: got {len(data_lines):,}, expected {expected_rows:,}")

    # Parse numeric data
    try:
        data = np.loadtxt(data_lines, dtype=np.float64)
    except ValueError as exc:
        errors.append(f"Failed parsing RGB rows: {exc}")
        return False, errors, meta

    if data.ndim != 2 or data.shape[1] != 3:
        errors.append(f"Expected (N, 3) RGB array, got shape {data.shape}")
        return False, errors, meta

    if not np.all(np.isfinite(data)):
        nan_count = int(np.isnan(data).sum())
        inf_count = int(np.isinf(data).sum())
        errors.append(f"Non-finite values detected: NaN={nan_count}, Inf={inf_count}")

    lo = domain_min if domain_min is not None else np.zeros(3)
    hi = domain_max if domain_max is not None else np.ones(3)
    if np.any(data < lo - 1e-9) or np.any(data > hi + 1e-9):
        errors.append(
            f"Values out of domain [{lo.tolist()}, {hi.tolist()}]: "
            f"min={data.min(axis=0).round(6).tolist()}, max={data.max(axis=0).round(6).tolist()}"
        )

    # Structural & color-science checks when shape matches 3D cube
    if lut_size is not None and data.shape == (lut_size ** 3, 3):
        cube = data.reshape(lut_size, lut_size, lut_size, 3)  # (B, G, R, 3)
        idx = np.arange(lut_size)
        neutral = cube[idx, idx, idx]
        neutral_luma = 0.2126 * neutral[:, 0] + 0.7152 * neutral[:, 1] + 0.0722 * neutral[:, 2]
        if expected_spec is None or expected_spec.reversal_depth <= 0.0:
            if np.any(np.diff(neutral_luma) < -1e-6):
                errors.append("Neutral diagonal luminance is not monotonic (tone inversion detected)")
        else:
            # Intentional Sabattier highlight reversal: shadows/midtones must still rise smoothly,
            # highlights must turn down above the peak, and pure white must not collapse to black.
            mid_idx = lut_size // 2
            if np.any(np.diff(neutral_luma[: mid_idx + 1]) < -1e-6):
                errors.append("Reversal profile shadows/midtones (0–50%) are not monotonic")
            if not (float(np.max(neutral_luma)) > float(neutral_luma[-1]) + 0.05):
                errors.append("Reversal profile did not invert highlights as expected")
            if float(neutral_luma[-1]) < 0.10:
                errors.append(f"Reversal profile white collapsed too close to black ({neutral_luma[-1]:.4f})")

        # R-fastest axis sanity checks:
        # Pure Red input = (B=0, G=0, R=max) -> cube[0, 0, -1]
        # Pure Green input = (B=0, G=max, R=0) -> cube[0, -1, 0]
        # Pure Blue input = (B=max, G=0, R=0) -> cube[-1, 0, 0]
        pure_r = cube[0, 0, -1]
        pure_g = cube[0, -1, 0]
        pure_b = cube[-1, 0, 0]

        if expected_spec is not None and expected_spec.mode in ("mono", "toned_mono"):
            if expected_spec.mode == "mono":
                max_chroma_dev = float(np.max(np.abs(data - data[:, 0:1])))
                if max_chroma_dev > 1e-6:
                    errors.append(f"Mono profile has non-achromatic outputs (max channel diff={max_chroma_dev:.6f})")
            rec709 = np.array([0.2126, 0.7152, 0.0722], dtype=np.float64)
            luma_r = float(np.dot(pure_r, rec709))
            luma_b = float(np.dot(pure_b, rec709))
            w_r, _, w_b = expected_spec.mono_weights
            if w_r > w_b and not (luma_r > luma_b):
                errors.append(
                    f"Axis-order / filter-weight mismatch: expected pure-red luma ({luma_r:.4f}) "
                    f"> pure-blue luma ({luma_b:.4f})"
                )
            elif w_b > w_r and not (luma_b > luma_r):
                errors.append(
                    f"Axis-order / filter-weight mismatch: expected pure-blue luma ({luma_b:.4f}) "
                    f"> pure-red luma ({luma_r:.4f})"
                )
        elif expected_spec is not None and expected_spec.palette_warm_stops:
            # A palette may turn bright red blue on purpose, so compare with the spec's own primaries.
            if float(np.max(np.abs(np.stack([pure_r, pure_g, pure_b]) - palette_primaries(expected_spec)))) > 2e-6:
                errors.append("R-fastest 3D axis-order check failed: pure RGB primaries do not match the palette")
            if float(np.max(np.abs(neutral - neutral[:, 0:1]))) > 1.5e-6:
                errors.append("Palette profile tints neutral grays")
        elif expected_spec is not None and expected_spec.mode == "color":
            if not (pure_r[0] > pure_r[2] and pure_b[2] > pure_b[0] and pure_g[1] > pure_g[0]):
                errors.append(
                    "R-fastest 3D axis-order check failed: pure RGB primaries are channel-swapped "
                    f"(R->{pure_r.round(4).tolist()}, G->{pure_g.round(4).tolist()}, B->{pure_b.round(4).tolist()})"
                )
        elif expected_spec is not None and expected_spec.mode == "false_color":
            # Expected color-infrared layout: green (foliage) -> red-dominant, blue -> blue-dominant,
            # red -> yellow (red and green both well above blue). Neutrals must stay neutral.
            if not (
                pure_g[0] > pure_g[1] + 0.05
                and pure_b[2] > pure_b[0] + 0.05
                and min(pure_r[0], pure_r[1]) > pure_r[2] + 0.05
            ):
                errors.append("False-color channel layout is wrong or axes are swapped")
            if float(np.max(np.abs(neutral - neutral[:, 0:1]))) > 1e-5:
                errors.append("False-color profile tints neutral grays")

        meta.update(
            {
                "title": title,
                "size": lut_size,
                "rows": int(data.shape[0]),
                "min_rgb": [round(float(v), 6) for v in data.min(axis=0)],
                "max_rgb": [round(float(v), 6) for v in data.max(axis=0)],
                "black_pt": [round(float(v), 6) for v in cube[0, 0, 0]],
                "mid_gray_pt": [round(float(v), 6) for v in cube[lut_size // 2, lut_size // 2, lut_size // 2]],
                "white_pt": [round(float(v), 6) for v in cube[-1, -1, -1]],
                "pure_red_out": [round(float(v), 4) for v in pure_r],
                "pure_green_out": [round(float(v), 4) for v in pure_g],
                "pure_blue_out": [round(float(v), 4) for v in pure_b],
            }
        )

    return len(errors) == 0, errors, meta


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build and verify 65-point .cube 3D LUTs for Masters — Anamorphic & CinemaScope Profiles."
    )
    parser.add_argument(
        "--build",
        action="store_true",
        help="Generate .cube LUT files into luts/ (default when --verify is not passed alone).",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Validate .cube LUT files (headers, 65**3 rows, finite values, domain bounds, axis order).",
    )
    parser.add_argument(
        "--profile",
        choices=[s.slug for s in PROFILE_SPECS],
        help="Restrict build/verify to a single profile slug.",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=LUTS_DIR,
        help="Output directory for .cube files (defaults to <repo-root>/luts).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    specs = (
        tuple(s for s in PROFILE_SPECS if s.slug == args.profile)
        if args.profile
        else PROFILE_SPECS
    )
    out_dir: Path = args.out_dir.resolve()

    do_build = args.build or not args.verify
    do_verify = args.verify

    if do_build:
        for spec in specs:
            out_path = write_cube(spec, out_dir=out_dir)
            print(f"[BUILD] {out_path.relative_to(REPO_ROOT) if out_path.is_relative_to(REPO_ROOT) else out_path}")

    if do_verify:
        all_ok = True
        for spec in specs:
            lut_path = out_dir / spec.filename
            ok, errors, meta = verify_cube(lut_path, expected_spec=spec)
            status = "PASS" if ok else "FAIL"
            rel = lut_path.relative_to(REPO_ROOT) if lut_path.is_relative_to(REPO_ROOT) else lut_path
            print(f"[VERIFY:{status}] {rel}")
            if meta:
                print(
                    f"  rows={meta['rows']:,} | black={meta['black_pt']} | "
                    f"mid={meta['mid_gray_pt']} | white={meta['white_pt']}"
                )
                print(
                    f"  primaries -> R:{meta['pure_red_out']} G:{meta['pure_green_out']} B:{meta['pure_blue_out']}"
                )
            for err in errors:
                print(f"  ERROR: {err}", file=sys.stderr)
            if not ok:
                all_ok = False
        return 0 if all_ok else 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
