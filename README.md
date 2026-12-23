# Photographers & Masters Profiles

Desktop-first, camera-literate catalog of **42 foundational photographers and cinematographers** (**43 verified Lightroom `.xmp` Enhanced Profiles** and **65-point `.cube` 3D LUTs**) spanning **1826–2023**:

- **Part I — Origins of Photography (1826–1867):** Niépce, Daguerre, Cornelius, Bayard, Talbot, Wehnert-Beckmann, Southworth & Hawes, Cameron *(UV/blue-sensitive historical spectral and substrate studies)*.
- **Part II — Darkroom, Landscape & Cibachrome (1866–1995):** Ansel Adams, Edward Weston, Carleton Watkins, Eliot Porter, Lewis Baltz, Stephen Shore, Christopher Burkett, Nan Goldin *(Zone System selenium silver gelatin, Group f/64 contact prints, American West conservation, New Topographics, and silver dye-bleach Cibachrome/Ilfochrome)*.
- **Part III — Masters of Cinematography (1919–2023):** Figueroa, Kaufman, Toland, Nykvist, Doyle, Bitzer, Cardiff, Miyagawa, Howe, Young, Zsigmond, Willis, Almendros, Storaro, Müller, Ballhaus, Kamiński, Hall, Richardson, Lubezki, Deakins, van Hoytema, Cronenweth, Wolski, Pope, Miranda.

No mobile shortcuts, no "pixie dust" presets, no baked vignettes or synthetic grain/scratches. Every profile is paired with a monograph stating the **rule broken**, **lighting requirement**, **optical translation caveat**, and **failure mode**.

See [`INDEX.md`](INDEX.md) for the full 42-artist catalog and links to all monographs.

## Quick Import into Adobe Lightroom

1. Download `Masters_Lightroom_Profiles.zip` from the latest GitHub Release (or generate it locally with `scripts/build_xmp.py --build --verify --zip`), or import the `.xmp` files directly from [`lightroom-xmp/`](lightroom-xmp/).
2. In **Lightroom Classic** (**Develop** module): **File → Import Develop Profiles and Presets…**
   In **Lightroom (Cloud / Desktop)**: **File → Import Profiles & Presets…**
3. Open the **Profile Browser** (**Edit (`E`) → Profile → Browse**) to find all three groups:
   - **Masters — Origins of Photography**
   - **Masters — Darkroom, Landscape & Cibachrome**
   - **Masters — Anamorphic & CinemaScope**

Full import and technical notes live in [`lightroom-xmp/README.md`](lightroom-xmp/README.md).

## Reproducible Build & Verification

The 225 MB `luts/*.cube` files are omitted from Git history and can be regenerated deterministically at any time:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# Build & verify all 43 65-point .cube 3D LUTs
.venv/bin/python scripts/build_lut.py --build --verify

# Build, round-trip verify & zip all 43 Lightroom .xmp Enhanced Profiles
.venv/bin/python scripts/build_xmp.py --build --verify --zip
```

## License

Copyright (c) 2026 Marco Suarez (`@suarezmarco111`). **All Rights Reserved.**
Free for personal and creative use on your own photography (your edited photos remain 100% yours), with **no resale, repackaging, rebranding, or unauthorized redistribution** of the profiles, LUTs, monographs, or scripts. See [`LICENSE`](LICENSE) for full terms.
