# Data

Export of 10 Nov 2026, IBTrACS tracks up to 8 Nov 2026. Column names are kept as produced by our scripts.

| File | Content | Made by |
|---|---|---|
| `storm_tracks_wp_1951-2026.csv` | Every track point of every Western Pacific storm since 1951 (mostly 3-hourly) | IBTrACS export |
| `storms.csv` | One row per storm: season, start/end, max JMA wind and pressure, typhoon yes/no | IBTrACS export |
| `landfall_japan_jma.csv` | One row per landfall (JMA 上陸 definition) since 1977: time (UTC), position, prefecture, region, wind | `tools/regions.py` |
| `typhoon_regions.csv` | Per storm and region: approach within 300 km (`ANNAEHERUNG`) and landfall (`LANDFALL`) | `tools/regions.py` |
| `regions_japan.geojson` | 9 regions (8 地方, Okinawa + Amami together), simplified for the screen | `tools/regions.py` |
| `japan_coast.geojson` | Coastline polygons of Japan | Natural Earth |

## Key columns

- `SID` unique storm id, `NAME`, `SEASON`, `ISO_TIME` (UTC), `LAT` / `LON` in degrees
- `TOKYO_WIND` max 10-minute wind by JMA in knots, **only from 1977**; `TOKYO_PRES` central pressure (hPa); `TOKYO_GRADE` JMA grade
- `DIST2LAND` distance to the nearest coast in km; `AUF_JAPAN` our flag: point lies over Japanese land
- Typhoon = `TOKYO_WIND` ≥ 64 kt

## Method

- **Landfall (上陸)**, JMA definition: the storm centre reaches the coast of Hokkaido, Honshu, Shikoku or Kyushu (not Okinawa, not small islands) while JMA grades it 3–5. Detected against GSI prefecture borders; the path between two fixes is sampled every ~1/40 so narrow peninsulas are not jumped over.
- **Check against JMA:** 141 landfalls 1977–2025, mean 1991–2020 = 3.1 per year (JMA normal 3.0), 2004 = 10 (record, as JMA), 2019 = 5. Known differences: we count Conson 2016 (JMA does not), and Krosa 2019 lands in Ehime for us instead of Hiroshima.
- **Typhoons formed per year:** counted like JMA, in the JST year a storm first reaches 34 kt (mean 25.1 = JMA normal).
- **Approach (接近):** a JMA typhoon comes within 300 km of a region's land, modelled on the JMA term.
- **Exposure level 1–5:** approaches per year + 3 × landfalls per year, cut at 2.5 / 3.25 / 4.25 / 6.0. Our own scale, not an official one.

## Regenerate

`tools/regions.py` needs `data/prefectures_japan.geojson`, which is not in the repository (13 MB, non-commercial licence). Download `japan.geojson` from [dataofjapan/land](https://github.com/dataofjapan/land), save it under that name, then run `python3 tools/regions.py` (needs `numpy`, `pandas`, `matplotlib`).

## Sources and terms

- **IBTrACS v04r01**, NOAA NCEI. Knapp, K. R., M. C. Kruk, D. H. Levinson, H. J. Diamond, C. J. Neumann (2010): The International Best Track Archive for Climate Stewardship (IBTrACS). *Bulletin of the American Meteorological Society* 91, 363–376. <https://www.ncei.noaa.gov/products/international-best-track-archive>
- **Natural Earth**, 1:10m land, public domain. <https://www.naturalearthdata.com>
- **Prefecture borders** (basis of `regions_japan.geojson`): 地球地図日本, Geospatial Information Authority of Japan (GSI), via <https://github.com/dataofjapan/land>. Non-commercial use with attribution.
