# Adobe Lightroom (`.xmp`) Enhanced Profiles

Ready-to-import Lightroom Enhanced Profiles (`crs:PresetType="Look"`) compiled directly from `../scripts/build_xmp.py` using Adobe's DNG SDK `dng_rgb_table` binary format (`32×32×32` 16-bit sRGB 3D LUT, zlib-compressed, Adobe Base-85 encoded, MD5-checked on round-trip, camera-agnostic, zero baked vignettes).

> **What `--verify` checks:** "Verified" in this repository means the build and binary round-trip integrity checks pass (the encoded XMP table decodes back to the exact LUT values within 16-bit quantization tolerance). It is a technical file-integrity check, not a claim that a profile physically reproduces a historical process.

**No Photoshop or Camera Raw required.**

---

## Quick Import into Adobe Lightroom

### Lightroom Classic
1. Open **Adobe Lightroom Classic** and switch to the **Develop** module (`D`).
2. In the top menu bar, click **File → Import Develop Profiles and Presets…**.
3. Select `Masters_Lightroom_Profiles.zip` (downloaded from [GitHub Releases](https://github.com/suarezmarco111/photographers-masters-profiles/releases) or built locally with `--zip`), or select individual `.xmp` files in this folder, and click **Import**.
4. Open the **Basic** panel → click the **Profile Browser** (four-squares icon next to *Profile*).
5. Your profiles appear organized under five groups:
   - **Masters — Origins of Photography** (`1826`–`1907`: Niépce through Lumière Autochrome, including Cyanotype, Pinhole, and Platinum/Palladium)
   - **Masters — Darkroom, Landscape & Cibachrome** (`1866`–`1995`: Adams, Weston, Watkins, Porter, Baltz, Shore, Burkett, Goldin, Man Ray & Lee Miller)
   - **Masters — Street & Reportage** (`1932`–`1980`: Cartier-Bresson, Moriyama, Gruyaert)
   - **Masters — Anamorphic & CinemaScope** (`1919`–`2023`: Figueroa through van Hoytema, plus Cronenweth, Wolski, Pope, and Miranda)
   - **Masters — Beyond the Visible** (`1908`–`2013`: Wood, Mosse, Hale, Hester & Scowen, Hubble Heritage)

### Lightroom (Cloud / Desktop)
1. Open **Adobe Lightroom**.
2. In the top menu bar, click **File → Import Profiles & Presets…**.
3. Download `Masters_Lightroom_Profiles.zip` from [GitHub Releases](https://github.com/suarezmarco111/photographers-masters-profiles/releases) and unzip it first. Select all the `.xmp` files (`Cmd+A` on Mac, `Ctrl+A` on Windows) and click **Import**.
4. Open any photo → press **`E`** (**Edit** panel) → **Profile** → **Browse** (4-square icon) to view all five groups *(profiles do not appear in the Presets panel)*.

---

## Installing or Updating: What to Expect

You don't need Terminal, Python or the scripts below for any of this.

- **First install:** import the files as described above. Some names end in `v2`. That is the current version, not a missing first part.
- **Updating from v1.5.0 or earlier:** import the new files the same way. The 26 black-and-white and toned profiles arrive as new `v2` entries. Use those and ignore the older entries with the same name.
- **Updating from v1.6.0:** of the existing profiles, only `Hester & Scowen — Pillars of Creation (1995)` changed. Import `HesterScowen_PillarsOfCreation_1995.xmp` and use the new `v2` entry.
- **Updating from v1.6.1:** nothing changed in the existing profiles. Import only the new `HubbleHeritage_HorseheadInfrared_2013.xmp`.
- **"This file has already been imported":** Lightroom already has that exact file. Click **OK**. Any new profiles in the same import are still added.
- **A profile is missing:** quit and reopen Lightroom, and look in the Profile Browser, not the Presets panel.

| Where | Status |
| :--- | :--- |
| Lightroom 10.1 on Mac | Install and update checked by hand for the full set; rendering checked with Solarization |
| Lightroom Classic, Lightroom on Windows, mobile | Not tested yet. Reports are welcome in [GitHub Issues](https://github.com/suarezmarco111/photographers-masters-profiles/issues) |

---

## Known Lightroom Limitations

Seen while testing these profiles in Lightroom 10.1 on a Mac in December 2026. Other versions may behave differently.

| What Lightroom does | What we do about it |
| :--- | :--- |
| When a changed profile keeps its ID, Lightroom stores both copies but went on using the older one, with no warning. | Every changed profile gets a new ID. |
| The Profile Browser shows only a name: no version, date or ID. | Changed profiles carry `v2` in their name. |
| Long names are cut off in the list, which can hide the `v2`. | In our tests the older entry came first and `v2` second. |
| "This file has already been imported" doesn't say which version is in use. | `lightroom_check.py` lists every stored copy and its version. |
| We found no way to delete an imported profile inside the app. [Other users report the same](https://community.adobe.com/questions-680/how-can-i-delete-custom-profiles-from-lightroom-cc-911289). | `lightroom_retire.py` moves old versions to a backup folder, with undo. |

None of this affects a first install. If you know a better way, please open a [GitHub Issue](https://github.com/suarezmarco111/photographers-masters-profiles/issues).

---

## For Developers: Checking, Updating and Cleaning Up

Lightroom keeps the copy it already has when a new file uses the same ID. Profiles that change therefore get a new ID and a version in their name, such as `v2`. Import the new files, then choose the `v2` entries. The old entries stay in the list until you move them out (see below).

`scripts/lightroom_check.py` helps with updates and testing on macOS. It only reads Lightroom's library:

```bash
.venv/bin/python scripts/lightroom_check.py check        # what Lightroom has, compared with this repository
.venv/bin/python scripts/lightroom_check.py stage        # copy only the files you need to import to a new folder
.venv/bin/python scripts/lightroom_check.py test-copy Adams_MoonriseHernandez_1941
.venv/bin/python scripts/lightroom_check.py compare original.jpg export.tif
```

To move old versions out of the list, quit Lightroom and run:

```bash
.venv/bin/python scripts/lightroom_retire.py list            # preview, changes nothing
.venv/bin/python scripts/lightroom_retire.py move            # move old versions to a backup folder in Documents
.venv/bin/python scripts/lightroom_retire.py undo FOLDER     # put them back
```

It only moves a version whose replacement is installed. This works on files Adobe does not document, and was tried with Lightroom 10.1 on one Mac, so keep the backup folder until you have checked photos edited with the old versions.

`compare` needs Pillow (`.venv/bin/python -m pip install pillow`) and an uncropped export with all metadata and no other edits.

---

## Rebuilding & Verifying `.xmp` Profiles

Run from the repository root (or any working directory) using the repository `.venv`:

```bash
.venv/bin/python scripts/build_xmp.py --build --verify --zip
```

### Technical Guarantees Enforced by `--verify`
- **XML & Metadata:** Strict XML validation, globally unique deterministic 32-char uppercase hex `crs:UUID`, `crs:PresetType="Look"`, `crs:CameraModelRestriction=""` (works on all cameras, RAW/DNG/TIFF/JPEG), `crs:SupportsAmount="True"` (default `100%`; the table allows `0`–`200%` for color and false-color profiles and `0`–`100%` for `mono` and `toned_mono`, because going past 100% on a black-and-white look brings the photo's own colors back inverted).
- **Spectral Preservation:** `crs:ConvertToGrayscale="False"` on all `mono` and `toned_mono` profiles so Lightroom passes intact RGB data into our panchromatic, orthochromatic, and 19th-century UV/blue halide lookup tables.
- **Binary Round-Trip:** Decodes every `crs:Table_<MD5>` payload back through Adobe Base-85, zlib decompression, and 16-bit delta reconstruction, verifying exact MD5 match, sRGB primaries/gamma footer (`primaries=0, gamma=1, gamut=0`), neutral-axis monotonicity (or controlled highlight reversal for Solarization), primary R/G/B orientation, and `<= 0.5 LSB` (`7.63e-6`) fidelity against `scripts/build_lut.py`.
