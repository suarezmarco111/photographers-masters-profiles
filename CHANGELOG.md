# Changelog

All notable changes to **Photographers & Masters Profiles** are documented here.

## v1.4.0 — Accuracy, Consistency, Samples & CI Cleanup
- **Historical & factual fixes (monographs 43–49):** Corrected Lumière Autochrome timeline relative to three-strip Technicolor (1932) and Kodachrome (1935); removed anachronistic Zone System wording and clarified photogravure provenance in Stieglitz (`45`); clarified Schwarzschild reciprocity failure vs. tonal approximation in Davison (`44`); separated *Hunter* (1972) and *Inu no kioku* in Moriyama (`48`); removed anachronistic 1933 Summar reference in Cartier-Bresson (`47`); softened film-stock and date claims in Gruyaert (`49`); softened interpretive phrasing in Atkins (`43`).
- **Privacy metadata (`crs:ContactInfo`):** Replaced personal email in `crs:ContactInfo` with the repository URL (`https://github.com/suarezmarco111/photographers-masters-profiles`) across `scripts/build_xmp.py` and all 50 `.xmp` files (`LICENSE` left unchanged).
- **Accuracy & scope clarity:** Defined `"verified"` explicitly across `README.md`, `INDEX.md`, and `lightroom-xmp/README.md` as build/round-trip technical verification (not physical reproduction of historical processes), and added explicit Part I (Origins) interpretation disclaimers.
- **Catalog consistency:** Renamed `INDEX.md` title to *Photographers & Masters Profiles: Full Catalog*, explained the 49-artist / 50-profile count (`01c` `Figueroa — Scope Translation`) and accession-number ordering, updated generated LUT size notes, and fixed relative `.zip` links to point to GitHub Releases.
- **Samples & CI:** Added `samples/` with an AI-generated CC0 1.0 reference image processed through 8 representative profiles (2 per Part) plus `.github/workflows/verify.yml` to run LUT and XMP build/verify checks automatically on pushes and pull requests.
- **Profile math unchanged:** Zero changes to any `.cube` LUT values, `.xmp` binary lookup tables, or `LICENSE`.

## v1.3.0 — 50-Profile Edition (49 Masters / 50 Profiles)
- Added Anna Atkins (Cyanotype, 1843), George Davison (Pinhole, 1890), Alfred Stieglitz (Platinum/Palladium interpretation, 1893), and Auguste & Louis Lumière (Autochrome, 1907) to Part I.
- Introduced Part III (*Masters — Street & Reportage*): Henri Cartier-Bresson, Daido Moriyama, and Harry Gruyaert.

## v1.2.0 — Neo-Noir & Cyberpunk 2.39:1 Architects (42 Masters / 43 Profiles)
- Added Jordan Cronenweth (*Blade Runner*, 1982), Dariusz Wolski (*Dark City*, 1998), Bill Pope (*The Matrix*, 1999), and Claudio Miranda (*Tron: Legacy*, 2010) to *Masters — Anamorphic & CinemaScope*.

## v1.1.0 — Darkroom, Landscape & Cibachrome (38 Masters / 39 Profiles)
- Added Part II (*Masters — Darkroom, Landscape & Cibachrome*): Ansel Adams, Edward Weston, Carleton Watkins, Eliot Porter, Lewis Baltz, Stephen Shore, Christopher Burkett, and Nan Goldin.

## v1.0.0 — Initial Catalog (30 Masters / 31 Profiles)
- Initial release with Part I (*Origins of Photography*, 1826–1867), Part IV (*Masters of Cinematography*, 1919–2023), 65-point `.cube` builder (`scripts/build_lut.py`), and DNG-SDK-exact Lightroom `.xmp` compiler (`scripts/build_xmp.py`).
