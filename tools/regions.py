"""One-off data prep: Japan regions + typhoon exposure per region and season.

  python3 tools/regions.py

Reads  data/prefectures_japan.geojson  (not in the repo, 13 MB, non-commercial licence: download japan.geojson from
                                       https://github.com/dataofjapan/land, source: 地球地図日本 / GSI Global Map Japan)
       data/storm_tracks_wp_1951-2026.csv
Writes data/regions_japan.geojson     one simplified MultiPolygon per region (for the screen)
       data/typhoon_regions.csv      SID, SEASON, REGION, ANNAEHERUNG, LANDFALL
       data/landfall_japan_jma.csv   one row per landfall: SID, YEAR (JST), NAME, ISO_TIME (UTC), LAT, LON, PREF, REGION, WIND_KT

Approach (接近), modelled on the JMA definition: the storm centre comes within 300 km of the region's land
while JMA grades it a 台風 (grade 3-5).
Landfall (上陸), JMA definition: the centre reaches the coast of Hokkaido, Honshu, Shikoku or Kyushu (not small
islands, not Okinawa) while graded 3-5. The track between two fixes is sampled every ~1/40 so narrow peninsulas
(Izu, Kii) are not jumped over. Check against JMA: 1991-2020 mean 3.1 (JMA 平年値 3.0), 2004 = 10, 2019 = 5.
"""
import csv, json
from pathlib import Path
import numpy as np
import pandas as pd
from matplotlib.path import Path as Poly

DATA = Path(__file__).resolve().parent.parent / "data"
FIRST_SEASON, RADIUS_KM = 1977, 300.0

REGIONS = {
    "Hokkaido": ["北海道"],
    "Tohoku": ["青森県", "岩手県", "宮城県", "秋田県", "山形県", "福島県"],
    "Kanto": ["茨城県", "栃木県", "群馬県", "埼玉県", "千葉県", "東京都", "神奈川県"],
    "Chubu": ["新潟県", "富山県", "石川県", "福井県", "山梨県", "長野県", "岐阜県", "静岡県", "愛知県"],
    "Kinki": ["三重県", "滋賀県", "京都府", "大阪府", "兵庫県", "奈良県", "和歌山県"],
    "Chugoku": ["鳥取県", "島根県", "岡山県", "広島県", "山口県"],
    "Shikoku": ["徳島県", "香川県", "愛媛県", "高知県"],
    "Kyushu": ["福岡県", "佐賀県", "長崎県", "熊本県", "大分県", "宮崎県", "鹿児島県"],
    "Okinawa": ["沖縄県"],
}
PREF2REG = {p: r for r, ps in REGIONS.items() for p in ps}


def rings_by_region():
    out = {r: [] for r in REGIONS}
    for f in json.load(open(DATA / "prefectures_japan.geojson", encoding="utf-8"))["features"]:
        g = f["geometry"]
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        for poly in polys:
            reg = PREF2REG[f["properties"]["nam_ja"]]
            ring = np.array(poly[0])
            if reg == "Kanto" and ring[:, 1].max() < 34.3:  # skip Izu + Ogasawara islands: far south of Kanto
                continue
            if reg == "Kyushu" and ring[:, 1].max() < 29.5:  # Amami/Tokara (Kagoshima) -> grouped with Okinawa
                reg = "Okinawa"
            out[reg].append(ring)
    return out


def area(r):
    x, y = r[:, 0], r[:, 1]
    return abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1))) / 2


def main_island_parts():
    """(prefecture, region, Path) for each prefecture's largest ring = its part of the four main islands."""
    out = []
    for f in json.load(open(DATA / "prefectures_japan.geojson", encoding="utf-8"))["features"]:
        pref = f["properties"]["nam_ja"]
        if pref == "沖縄県":
            continue
        g = f["geometry"]
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        out.append((pref, PREF2REG[pref], Poly(max((np.array(p[0]) for p in polys), key=area))))
    return out


def landfalls(t):
    """First point where a JMA 台風 (grade 3-5) reaches one of the four main islands, per storm."""
    parts, s, out = main_island_parts(), np.linspace(0, 1, 40), []
    for sid, g in t.sort_values("ISO_TIME").groupby("SID"):
        lo, la, gr, wind = g.LON.to_numpy(), g.LAT.to_numpy(), g.TOKYO_GRADE.to_numpy(), g.TOKYO_WIND.to_numpy()
        tm = pd.to_datetime(g.ISO_TIME).to_numpy()
        if lo.max() < 128 or la.max() < 30:  # never near the main islands
            continue
        for k in range(len(g) - 1):
            if gr[k] not in (3, 4, 5):
                continue
            pts = np.c_[lo[k] + s * (lo[k + 1] - lo[k]), la[k] + s * (la[k + 1] - la[k])]
            hits = [(ins.argmax(), pref, reg) for pref, reg, p in parts if (ins := p.contains_points(pts)).any()]
            if hits:
                j, pref, reg = min(hits)
                when = pd.Timestamp(tm[k] + (tm[k + 1] - tm[k]) * s[j])
                out.append({"SID": sid, "YEAR": (when + pd.Timedelta(hours=9)).year, "NAME": g.NAME.iloc[0],
                            "ISO_TIME": when.strftime("%Y-%m-%d %H:%M:%S"), "LAT": round(pts[j][1], 2),
                            "LON": round(pts[j][0], 2), "PREF": pref, "REGION": reg,
                            "WIND_KT": "" if np.isnan(wind[k]) else wind[k]})
                break
    return pd.DataFrame(out)


def thin(ring, step):
    keep = [ring[0]]
    for p in ring[1:]:
        if abs(p[0] - keep[-1][0]) + abs(p[1] - keep[-1][1]) >= step:
            keep.append(p)
    return np.array(keep)


def main():
    rings = rings_by_region()

    # screen geometry: drop specks, thin vertices
    feats = []
    for reg, rs in rings.items():
        polys = []
        for r in rs:
            span = np.ptp(r[:, 0]) + np.ptp(r[:, 1])
            if span < 0.08:
                continue
            t = thin(r, 0.03)
            if len(t) >= 4:
                polys.append([[[round(x, 3), round(y, 3)] for x, y in t] + [[round(t[0][0], 3), round(t[0][1], 3)]]])
        feats.append({"type": "Feature", "properties": {"region": reg},
                      "geometry": {"type": "MultiPolygon", "coordinates": polys}})
    json.dump({"type": "FeatureCollection", "features": feats}, open(DATA / "regions_japan.geojson", "w", encoding="utf-8"))

    # exposure
    t = pd.read_csv(DATA / "storm_tracks_wp_1951-2026.csv",
                    usecols=["SID", "SEASON", "NAME", "ISO_TIME", "LAT", "LON", "TOKYO_GRADE", "TOKYO_WIND"])
    t = t[t.SEASON >= FIRST_SEASON - 1]  # storms of late 1976 can make landfall in 1977
    lf = landfalls(t)
    lf = lf[lf.YEAR >= FIRST_SEASON]
    lf.to_csv(DATA / "landfall_japan_jma.csv", index=False)
    landfall = dict(zip(lf.SID, lf.REGION))
    t = t[(t.SEASON >= FIRST_SEASON) & t.TOKYO_GRADE.isin([3, 4, 5])]
    lat, lon = np.radians(t.LAT.to_numpy()), np.radians(t.LON.to_numpy())
    near = {}
    for reg, rs in rings.items():
        v = np.radians(np.vstack([thin(r, 0.1) for r in rs]))
        hit = np.zeros(len(t), bool)
        for k in range(0, len(v), 200):  # chunked haversine
            c = v[k:k + 200]
            a = (np.sin((lat[:, None] - c[None, :, 1]) / 2) ** 2 +
                 np.cos(lat[:, None]) * np.cos(c[None, :, 1]) * np.sin((lon[:, None] - c[None, :, 0]) / 2) ** 2)
            hit |= (2 * 6371 * np.arcsin(np.sqrt(a))).min(axis=1) <= RADIUS_KM
        near[reg] = set(t.SID[hit])

    seasons = t.groupby("SID").SEASON.first()
    seasons = pd.concat([seasons, lf[~lf.SID.isin(seasons.index)].set_index("SID").YEAR])
    with open(DATA / "typhoon_regions.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["SID", "SEASON", "REGION", "ANNAEHERUNG", "LANDFALL"])
        for reg in REGIONS:
            for sid in sorted(near[reg] | {s for s, g in landfall.items() if g == reg}):
                w.writerow([sid, seasons[sid], reg, sid in near[reg], landfall.get(sid) == reg])

    last = int(t.SEASON.max()) - 1   # current season is incomplete
    n = last - FIRST_SEASON + 1
    print(f"Mean {FIRST_SEASON}-{last} ({n} seasons): approaches/year, landfalls total")
    for reg in REGIONS:
        a = sum(1 for s in near[reg] if seasons[s] <= last) / n
        nl = sum(1 for s, g in landfall.items() if g == reg and seasons[s] <= last)
        print(f"  {reg:9s} {a:4.1f}  {nl:3d}")
    print("Landfalls assigned:", len(landfall))
    per_year = lf.YEAR.value_counts()
    print("Landfalls/year 1991-2020:", round(sum(per_year.get(y, 0) for y in range(1991, 2021)) / 30, 1),
          "| 2004:", per_year.get(2004, 0), "| 2019:", per_year.get(2019, 0))
    assert per_year.get(2004) == 10 and per_year.get(2019) == 5, "JMA: 2004 = 10, 2019 = 5 landfalls"


if __name__ == "__main__":
    main()
