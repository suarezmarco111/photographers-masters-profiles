# Before / After Comparison Samples

Eight representative profiles (two each from Parts I–IV of the five-Part catalog) applied directly to a single ungraded reference image using exact trilinear interpolation of each profile's 65-point `.cube` LUT—no Lightroom sliders, no cropping, no added grain, and no vignettes.

## Source Image Provenance & License
- **`00_original.jpg`** is an **AI-generated** daylight reference image created specifically for this repository to benchmark sky filtration, warm stone, foliage, red accents, wet speculars, and deep doorway shadows in a single frame.
- `00_original.jpg` and the rendered sample previews in this folder are dedicated to the public domain under **CC0 1.0** for testing and inspection. *(The `.xmp` profiles, `.cube` LUTs, monographs, and generator scripts remain governed by the repository [`LICENSE`](../LICENSE).)*

## Ungraded Reference (`00_original.jpg`)

![Ungraded Reference](00_original.jpg)

## Part I — Origins of Photography

| `Atkins — British Algae Cyanotype (1843)` | `Lumière — Autochrome (1907)` |
| :---: | :---: |
| ![Atkins Cyanotype](01_atkins_cyanotype_1843.jpg) | ![Lumière Autochrome](02_lumiere_autochrome_1907.jpg) |
| Strong Prussian-blue monochrome shift, lifted matte shadows, brightened blue sky, and darkened warm foliage/red accents ([monograph](../monographs/43-atkins-british-algae-cyanotype-1843.md)) | Subtle desaturation (-10.7% mean sat), gently lifted shadows, and mildly muted reds/blues—restrained on neutral sunlit stone ([monograph](../monographs/46-lumiere-autochrome-1907.md)) |

## Part II — Darkroom, Landscape & Cibachrome

| `Adams — Moonrise, Hernandez (1941)` | `Burkett — Intimations of Paradise (1995)` |
| :---: | :---: |
| ![Adams Moonrise](03_adams_moonrise_1941.jpg) | ![Burkett Cibachrome](04_burkett_cibachrome_1995.jpg) |
| Wratten #25-class red-filtered B&W: dark charcoal blue sky, bright white clouds & sunlit warm stone, subtle cool-selenium shadow tint. *(Optical note: as with a physical red filter, very saturated blues drop to near black and skin tones/warm stone render very light.)* ([monograph](../monographs/31-adams-moonrise-hernandez-1941.md)) | Moderate contrast and saturation lift (+6.1% mean sat), cleaner warm stone/reds, and slightly deeper doorway shadows ([monograph](../monographs/37-burkett-intimations-of-paradise-1995.md)) |

## Part III — Street & Reportage

| `Moriyama — Stray Dog, Misawa (1971)` | `Gruyaert — Made in Belgium (1980)` |
| :---: | :---: |
| ![Moriyama Stray Dog](05_moriyama_stray_dog_1971.jpg) | ![Gruyaert Made in Belgium](06_gruyaert_made_in_belgium_1980.jpg) |
| Steep *Provoke*-era B&W S-curve (`p05 0.4%`, `p95 95.3%`, neutral panchromatic weights): crushed doorway/ivy blacks and glaring sunlit highlights while keeping stone midtone texture; unfiltered blue sky renders bright pale gray ([monograph](../monographs/48-moriyama-stray-dog-misawa-1971.md)) | Subtle contrast increase (+2.2% std), slightly deeper shadows, and restrained saturation lift (+2.8%)—subtle on bright daylight stone ([monograph](../monographs/49-gruyaert-made-in-belgium-1980.md)) |

## Part IV — Masters of Cinematography

| `Figueroa — Enamorada (1946)` | `Cronenweth — Blade Runner (1982)` |
| :---: | :---: |
| ![Figueroa Enamorada](07_figueroa_enamorada_1946.jpg) | ![Cronenweth Blade Runner](08_cronenweth_blade_runner_1982.jpg) |
| Wratten #23A-class orange-red filtered B&W: strongly darkened mid-dark sky (`27.5%` on chart, softer than Adams's `#25`), bright clouds, and smooth sculpted silver stone midtones ([monograph](../monographs/01-figueroa-enamorada-1946.md)) | Subtle cool desaturation (-5.8% mean sat, slight red reduction) and gentle contrast lift—close to original on sunlit daylight scenes; tuned for backlit night/haze ([monograph](../monographs/39-cronenweth-blade-runner-1982.md)) |

## Objective Programmatic Filter Test Chart (`filter_test_chart.png` & `filter_test_strip.png`)

To evaluate channel filtration, saturation shifts, and tone-curve contrast independently of photographic scene content, **`filter_test_chart.png`** is generated programmatically (pure NumPy/PNG, no AI image) with seven flat sRGB patches plus a 12-step discrete and continuous neutral gray ramp (`0–255`):

- **Sky blue:** `RGB(90, 140, 215)`
- **Cloud white:** `RGB(245, 245, 245)`
- **Foliage green:** `RGB(65, 115, 55)`
- **Stone orange:** `RGB(195, 145, 90)`
- **Red:** `RGB(205, 40, 40)`
- **Skin tone:** `RGB(205, 155, 130)`
- **Mid-gray:** `RGB(128, 128, 128)`

![Programmatic Filter Test Chart](filter_test_chart.png)

### Before / After Strip (Original + 8 Sample LUTs)

Each row applies the corresponding 65-point `.cube` LUT directly to `filter_test_chart.png` via exact trilinear interpolation:

![Before / After Filter Test Strip](filter_test_strip.png)
