# Changelog

All notable changes to **Photographers & Masters Profiles** are documented here.

## v1.7.0 — Hubble Infrared (55 Monographs / 56 Profiles)
- Added monograph #55 and profile #55: `Hubble Heritage — Horsehead IR (2013)` in Part V (`Masters — Beyond the Visible`), a rust and silver-blue palette inspired by Hubble's two-filter infrared Horsehead Nebula. It is a color look: visible RGB holds no infrared data, and dust does not become transparent.
- Its Lightroom Amount stops at 100%, like #54, because higher values push the colors toward green.
- The LUT and XMP checks now compare a palette look's pure red, green and blue with its own design, because #55 turns bright red into silver-blue on purpose.
- The existing 55 profiles are unchanged.

## v1.6.1 — New Hubble Palette (54 Monographs / 55 Profiles)
- Redesigned profile #54 `Hester & Scowen — Pillars of Creation (1995)`: faint red now becomes olive, mid red gold and bright red peach, with muted teal-blue for greens and teals. Neutral grays stay neutral. It remains a simulated look, not SHO data.
- Limited #54's Lightroom Amount to 100%, because higher values push its gold toward green.
- Gave #54 a new Lightroom ID and `v2` in its Lightroom name, so it installs beside the v1.6.0 version instead of being ignored.
- The other 54 profiles are unchanged.

## v1.6.0 — Beyond the Visible & Lightroom Updates (54 Monographs / 55 Profiles)
- Documented the browser viewer's 4096 px long-edge scaling limit in `README.md` and `docs/index.html`.
- Added Part V (*Beyond the Visible*, 1908–2011) with three new monographs and profiles (`#51` Wood — Infrared Landscapes 1910, `#52` Mosse — Infra 2011, `#53` Hale — Solar Hydrogen-Alpha 1908), `ir_gain` foliage-lift and `false_color` LUT mode, and Lightroom group `Masters — Beyond the Visible`.
- Added monograph #54 and profile #54: `Hester & Scowen — Pillars of Creation (1995)` in Part V (`Masters — Beyond the Visible`), a broadband RGB interpretation of the Hubble WFPC2 SHO narrowband palette (catalog now 54 monographs / 55 profiles across five Parts).
- Limited the Lightroom profile Amount to 100% in the 26 `mono` and `toned_mono` `.xmp` profiles, because higher values bring the photo's own colors back inverted. The looks at 100% are unchanged, the 29 color and false-color profiles keep 0–200%, and `scripts/build_xmp.py --verify` now checks the range.
- Gave those 26 profiles new Lightroom IDs and a `v2` in their Lightroom names. Lightroom keeps using the copy it already has when a new file reuses its ID, so the update would otherwise not take effect. The old copies stay in Lightroom until you move them out with `scripts/lightroom_retire.py`.
- Added `scripts/lightroom_check.py`, which compares Lightroom's stored profiles with the repository, prepares only the files that need importing, makes uniquely named test copies, and compares an exported photo with the profile's design. It never writes to Lightroom's library.
- Added `scripts/lightroom_retire.py`, which moves old profile versions out of Lightroom's library into a backup folder once their replacements are installed, and can put them back.
- Added plain install and update guidance and a list of known Lightroom limitations to `lightroom-xmp/README.md`.

## v1.5.0 — Browser Viewer, Solarization & Credits (50 Monographs / 51 Profiles)
- **Interactive Browser Viewer (`docs/`):** Added client-side WebGL 33-point trilinear LUT viewer on GitHub Pages (`https://suarezmarco111.github.io/photographers-masters-profiles/`) with before/after split slider, monograph panel, phone-width responsive layout, strength labels (`subtle` / `moderate` / `strong`), `Exaggerate` preview (`1.0x`–`3.0x`), anamorphic `Desqueeze` selector (`1.0x`–`2.0x`) with desqueezed PNG export, and reload/navigation control-state sync (`autocomplete="off"` + `pageshow`).
- **New monograph #50 & profile #50:** Added `Man Ray & Lee Miller — Solarization (c. 1930)` in Part II (*Masters — Darkroom, Landscape & Cibachrome*) with an optional mono highlight-reversal curve (`reversal_start=0.55`, `reversal_full=1.00`, `reversal_depth=0.75`; off for all 50 existing profiles, which remain unchanged since `v1.4.0`).
- **Fact-checking & Sources:** Fact-checked monographs `01`–`42`, applied verified corrections, and added checked `## Sources` sections with `(supports: ...)` annotations to all 50 monographs plus a *How to Read the Monographs* guide in `README.md`.
- **Credits:** Added collaboration credits to `README.md` and the viewer footer.

## v1.4.0 — Accuracy, Consistency, Samples & CI Cleanup
- **Historical & factual fixes (monographs 43–49):** Corrected Lumière Autochrome timeline relative to three-strip Technicolor (1932) and Kodachrome (1935); removed anachronistic Zone System wording and clarified photogravure provenance in Stieglitz (`45`); clarified Schwarzschild reciprocity failure vs. tonal approximation in Davison (`44`); separated *Hunter* (1972) and *Inu no kioku* in Moriyama (`48`); removed anachronistic 1933 Summar reference in Cartier-Bresson (`47`); softened film-stock and date claims in Gruyaert (`49`); softened interpretive phrasing in Atkins (`43`).
- **Privacy metadata (`crs:ContactInfo`):** Replaced personal email in `crs:ContactInfo` with the repository URL (`https://github.com/suarezmarco111/photographers-masters-profiles`) across `scripts/build_xmp.py` and all 50 `.xmp` files (`LICENSE` left unchanged).
- **Accuracy & scope clarity:** Defined `"verified"` explicitly across `README.md`, `INDEX.md`, and `lightroom-xmp/README.md` as build/round-trip technical verification (not physical reproduction of historical processes), and added explicit Part I (Origins) interpretation disclaimers.
- **Catalog consistency:** Renamed `INDEX.md` title to *Photographers & Masters Profiles: Full Catalog*, explained the 49-artist / 50-profile count (`01c` `Figueroa — Scope Translation`) and accession-number ordering, updated generated LUT size notes, and fixed relative `.zip` links to point to GitHub Releases.
- **Profile retuning (`31` Adams, `01` Figueroa, `48` Moriyama only):**
  - `31` **Adams — Moonrise, Hernandez (1941):** Updated gray-conversion weights from `(0.56, 0.38, 0.06)` to `(1.08, 0.04, -0.12)` (Kodak Wratten No. 25 deep red filter class with sRGB opponent blue compensation) so blue skies darken below 25% luminance while neutral white clouds stay above 85%; documented the red-filter trade-off (saturated blues near black; warm stone/skin very light) and Adams's *Examples* filter provenance.
  - `01` **Figueroa — Enamorada (1946):** Updated gray-conversion weights from `(0.62, 0.33, 0.05)` to `(0.96, 0.12, -0.08)` (Wratten #23A light-red / red-orange filter class) so blue skies darken to `27.5%` on the chart while preserving smooth sculpted silver midtones (`01c Figueroa — Scope Translation` unchanged).
  - `48` **Moriyama — Stray Dog, Misawa (1971):** Retuned tone curve from `contrast=6.2, pivot=0.47, midtone_gamma=1.04, black_floor=0.002, white_ceiling=0.998` to `contrast=11.0, pivot=0.50, midtone_gamma=1.00, black_floor=0.0, white_ceiling=1.0` (neutral panchromatic weights unchanged) for a steep, smooth *Provoke*-era S-curve (`20%→3.2%`, `50%→50.0%`, `80%→96.8%`).
  - All other 47 profiles' `.cube` LUTs and `.xmp` lookup tables remain unchanged (`LICENSE` unchanged).
- **Samples, programmatic test chart & CI:** Added `samples/` with an AI-generated CC0 1.0 reference image processed through 8 representative profiles (2 per Part), a programmatically generated color/gray-ramp chart (`samples/filter_test_chart.png`) and before/after strip (`samples/filter_test_strip.png`), caption descriptions audited against measured outputs, and `.github/workflows/verify.yml` to run LUT and XMP build/verify checks automatically on pushes and pull requests.

## v1.3.0 — 50-Profile Edition (49 Masters / 50 Profiles)
- Added Anna Atkins (Cyanotype, 1843), George Davison (Pinhole, 1890), Alfred Stieglitz (Platinum/Palladium interpretation, 1893), and Auguste & Louis Lumière (Autochrome, 1907) to Part I.
- Introduced Part III (*Masters — Street & Reportage*): Henri Cartier-Bresson, Daido Moriyama, and Harry Gruyaert.

## v1.2.0 — Neo-Noir & Cyberpunk 2.39:1 Architects (42 Masters / 43 Profiles)
- Added Jordan Cronenweth (*Blade Runner*, 1982), Dariusz Wolski (*Dark City*, 1998), Bill Pope (*The Matrix*, 1999), and Claudio Miranda (*Tron: Legacy*, 2010) to *Masters — Anamorphic & CinemaScope*.

## v1.1.0 — Darkroom, Landscape & Cibachrome (38 Masters / 39 Profiles)
- Added Part II (*Masters — Darkroom, Landscape & Cibachrome*): Ansel Adams, Edward Weston, Carleton Watkins, Eliot Porter, Lewis Baltz, Stephen Shore, Christopher Burkett, and Nan Goldin.

## v1.0.0 — Initial Catalog (30 Masters / 31 Profiles)
- Initial release with Part I (*Origins of Photography*, 1826–1867), Part IV (*Masters of Cinematography*, 1919–2023), 65-point `.cube` builder (`scripts/build_lut.py`), and DNG-SDK-exact Lightroom `.xmp` compiler (`scripts/build_xmp.py`).
