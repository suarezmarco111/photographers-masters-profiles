# Photographers & Masters Profiles

**Version:** `v1.7.0` ([`CHANGELOG.md`](CHANGELOG.md))

Desktop-first, camera-literate catalog of **55 monographs** covering foundational photographers, cinematographers, and scientific imaging pioneers (**56 Lightroom `.xmp` Enhanced Profiles** and **65-point `.cube` 3D LUTs**, build- and round-trip-verified) spanning **1826–2023**. The extra profile is `Figueroa — Scope Translation` (listed as `01c` in [`INDEX.md`](INDEX.md)), a color-translation companion study to Gabriel Figueroa's monochrome `01`.

> **Scope & accuracy note:** Throughout this repository, **"verified"** means the automated build and round-trip integrity checks pass (LUT lattice, headers, MD5 hashes, UUIDs, and XMP binary tables match within 16-bit quantization tolerance)—it does **not** mean a profile reproduces the exact look of an original historical process. In particular, the **Part I (Origins)** profiles are tonal and color interpretations in the spirit of each process, not reproductions of its spectral response or materials.

- **Part I — Origins of Photography (1826–1907):** Niépce, Daguerre, Cornelius, Bayard, Anna Atkins *(Cyanotype)*, Talbot, Wehnert-Beckmann, Southworth & Hawes, Cameron, George Davison *(Pinhole)*, Alfred Stieglitz *(Platinum/Palladium)*, Auguste & Louis Lumière *(Autochrome)*.
- **Part II — Darkroom, Landscape & Cibachrome (1866–1995):** Ansel Adams, Edward Weston, Carleton Watkins, Eliot Porter, Lewis Baltz, Stephen Shore, Christopher Burkett, Nan Goldin, Man Ray & Lee Miller *(Zone System selenium silver gelatin, Group f/64 contact prints, American West conservation, New Topographics, silver dye-bleach Cibachrome/Ilfochrome, and Sabattier solarization)*.
- **Part III — Street & Reportage (1932–1980):** Henri Cartier-Bresson *(European 35mm reportage)*, Daido Moriyama *(Japanese Provoke pushed monochrome)*, Harry Gruyaert *(European Kodachrome-era color street)*.
- **Part IV — Masters of Cinematography (1919–2023):** Figueroa, Kaufman, Toland, Nykvist, Doyle, Bitzer, Cardiff, Miyagawa, Howe, Young, Zsigmond, Willis, Almendros, Storaro, Müller, Ballhaus, Kamiński, Hall, Richardson, Lubezki, Deakins, van Hoytema, Cronenweth, Wolski, Pope, Miranda.
- **Part V — Beyond the Visible (1908–2013):** Robert W. Wood *(near-infrared landscape simulation)*, Richard Mosse *(Kodak Aerochrome color-infrared interpretation)*, George Ellery Hale *(solar hydrogen-alpha spectroheliogram with modern gold false color)*, Jeff Hester & Paul Scowen *(Hubble WFPC2 simulated SHO narrowband palette)*, the Hubble Heritage Team *(Hubble WFC3 infrared Horsehead palette)*.

No mobile shortcuts, no "pixie dust" presets, no baked vignettes or synthetic grain/scratches. Every profile is paired with a monograph stating the **rule broken**, **lighting requirement**, **optical translation caveat**, and **failure mode**.

See [`INDEX.md`](INDEX.md) for the full 55-monograph / 56-profile catalog across five Parts and links to all monographs, [`samples/README.md`](samples/README.md) for before/after comparisons from Parts I–IV, and the **[Interactive Browser Viewer](https://suarezmarco111.github.io/photographers-masters-profiles/)** (`docs/`) to test all 56 profiles locally on your own photos beside each master's monograph (100% client-side WebGL; photos never leave your computer). The browser viewer includes an anamorphic **Desqueeze** preview/export selector (`1.0x`–`2.0x`) for horizontally squeezed footage and an **Exaggerate** preview slider for subtle profiles. Photos larger than 4096 px on the long edge are scaled down for preview and export; use the Lightroom/LUT files for full-resolution work.

## How to Read the Monographs

- The profiles are tonal and color **interpretations**, not physical reproductions of the original photographic processes, lenses, or film stocks.
- Each monograph lists its checked sources in a `## Sources` section at the bottom, prioritizing museum/archive records, manufacturer publications, and primary accounts (with secondary references labeled explicitly).
- Any detail noted as *"not independently verified"* is exactly that—retained transparently rather than presented as established fact.
- Corrections, primary citations, and archival references are welcome via [GitHub Issues](https://github.com/suarezmarco111/photographers-masters-profiles/issues).

## Before / After Preview

| Ungraded Reference | `Atkins — Cyanotype (1843)` | `Adams — Moonrise (1941)` | `Burkett — Cibachrome (1995)` |
| :---: | :---: | :---: | :---: |
| ![Original](samples/00_original.jpg) | ![Atkins](samples/01_atkins_cyanotype_1843.jpg) | ![Adams](samples/03_adams_moonrise_1941.jpg) | ![Burkett](samples/04_burkett_cibachrome_1995.jpg) |

See all 8 photo comparisons (two each from Parts I–IV), the programmatic color/gray-ramp test chart ([`filter_test_chart.png`](samples/filter_test_chart.png) & [`filter_test_strip.png`](samples/filter_test_strip.png)), and provenance notes in [`samples/README.md`](samples/README.md). *(Note: `00_original.jpg` is an **AI-generated** reference image dedicated under CC0 1.0, processed directly through each profile's 65-point `.cube` LUT.)*

## Quick Import into Adobe Lightroom

1. Download `Masters_Lightroom_Profiles.zip` from the latest [GitHub Release](https://github.com/suarezmarco111/photographers-masters-profiles/releases) (or generate it locally with `scripts/build_xmp.py --build --verify --zip`) and unzip it, or import the `.xmp` files directly from [`lightroom-xmp/`](lightroom-xmp/).
2. In **Lightroom Classic** (**Develop** module): **File → Import Develop Profiles and Presets…**
   In **Lightroom (Cloud / Desktop)**: **File → Import Profiles & Presets…**
3. Open the **Profile Browser** (**Edit (`E`) → Profile → Browse**) to find all five groups:
   - **Masters — Origins of Photography**
   - **Masters — Darkroom, Landscape & Cibachrome**
   - **Masters — Street & Reportage**
   - **Masters — Anamorphic & CinemaScope**
   - **Masters — Beyond the Visible**

Some names end in `v2`: that is the current version. If you are updating, or Lightroom says a file "has already been imported", see [what to expect](lightroom-xmp/README.md#installing-or-updating-what-to-expect) and the [known Lightroom limitations](lightroom-xmp/README.md#known-lightroom-limitations).

Full import and technical notes live in [`lightroom-xmp/README.md`](lightroom-xmp/README.md).

## Reproducible Build & Verification

The ~355 MB of generated `luts/*.cube` files are omitted from Git history and can be regenerated deterministically at any time:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# Build & verify all 56 65-point .cube 3D LUTs
.venv/bin/python scripts/build_lut.py --build --verify

# Build, round-trip verify & zip all 56 Lightroom .xmp Enhanced Profiles
.venv/bin/python scripts/build_xmp.py --build --verify --zip
```

## Credits

Created by suarezmarco111 (concept, direction, review and all decisions), built as a human and AI collaboration with Claude (Anthropic), which wrote the briefs and audited the work, and Gemini (Google), which implemented it. The sample photo in samples/ is AI-generated (CC0).

## License

Copyright (c) 2026 Marco Suarez (`@suarezmarco111`). **All Rights Reserved.**
Free for personal and creative use on your own photography (your edited photos remain 100% yours), with **no resale, repackaging, rebranding, or unauthorized redistribution** of the profiles, LUTs, monographs, or scripts. See [`LICENSE`](LICENSE) for full terms.
