"""Typhoon Sand Table – laptop app (Python stdlib only; pyserial for the real machine).

  python3 app.py --sim      -> simulation without machine: the puck moves only on screen, 10x faster
  python3 app.py            -> connects to the Arduino (USB) and opens the interface in the browser
  python3 app.py --test     -> self-check of data + path generation
  python3 app.py --corner   -> carriage was pushed by hand into the start corner (against both end stops)
  python3 app.py --demo     -> all feeds x DEMO_SPEED (for filming)
  python3 app.py --no-browser

Without --corner the app continues from the last position saved in position.json (written after every real move).


How data becomes motion:
  1. Landfall = storm centre reaches Japan while JMA still grades it a 台風 (grade 3-5), seasons from 1977.
  2. Each track is clipped exactly at the map frame, so it starts/ends on the frame line.
  3. Tracks are rounded (Chaikin) so the ball does not get thrown off at corners.
  4. Empty moves run only along the map frame; a track that ends inside the map is retraced in its own groove.
  5. Landfall = marker in the move list; the puck drives on, the screen shows 上陸 for LANDFALL_SHOW_S.
"""
import csv, glob, json, math, os, sys, threading, time, webbrowser
from collections import Counter, deque
from datetime import datetime, timedelta
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"

# ---- Calibration knobs (adjust on site) ----
PLATE_W, PLATE_H = 280.0, 315.0   # usable travel in mm, same as X_MAX/Y_MAX in the firmware (found by jogging 11.11.)
STOP_GAP_X, STOP_GAP_Y = 5.0, 7.0  # coordinate 0 sits this far from the start-corner end stops (tuned 11.11.)
LOG = HERE / "run_log.csv"        # every real move: time, job, storm, x, y, speed (simulation is not logged)
POS_FILE = HERE / "position.json" # last real carriage position, so a restart does not need re-homing
# mm/min, same on land and sea. The storm draws slowly, the way back in its own groove runs at full speed.
# Lower DRAW_F if the puck loses the magnet.
DRAW_F, RETRACE_F, TRAVEL_F, WIPE_F = 2250, 4000, 4000, 4000
WIPE_SPACING = 10.0               # row distance when smoothing the sand (~ ball diameter)
SMOOTH_PASSES = 2                 # Chaikin passes; 0 = raw 3-hour points
MIN_SEG = 2.5                     # drop track points closer than this (mm) -> fewer serial round trips
LANDFALL_SHOW_S = 3.0             # the screen shows 上陸 LANDFALL this long; the puck does not stop
# Printed map (hardware/stl/japan_map_part1-4.stl, 505 x 505 mm tray): Mercator, fitted to the coastline (97 % overlap).
# tray mm = lon * MAP_SCALE[0] + MAP_OFFSET[0], mercator_deg(lat) * MAP_SCALE[1] + MAP_OFFSET[1]
MAP_SCALE = (16.290, 16.240)        # mm per degree
MAP_OFFSET = (-1909.20, -608.38)    # STL coordinates (X 0..505 left->right, Y -252.5..252.5 front->back)
# STL point above the magnet at machine X0 Y0. Measured 13.11. with the carriage against the start-corner stops
# (machine X-5 Y-7): puck centre 119 mm from the left and 84 mm from the front outer edge of the tray
# -> (119 + 5, -252.5 + 84 + 7). If the drawn lines sit off the printed map, shift this:
# + x moves the drawing left on the map, + y moves it down.
TRAY_AT = (124.0, -161.5)
FIRST_SEASON = 1977               # JMA wind speeds exist from here on
DEMO_SPEED = 2.0                 # --demo: all feeds x this (for filming). Lower it if the motors rattle or the ball drops off
MAX_F = 4000                     # mm/min; firmware caps at ~4400 (X) and has no acceleration ramp
SPEED = DEMO_SPEED if "--demo" in sys.argv else 1.0
SIM_FACTOR = 10                   # simulation runs this many times faster than real
# Preset seasons, chronological. Captions use only facts from our own data.
RECOMMENDED = {
    2004: ("上陸がもっとも多かった年", "The season with the most landfalls"),
    2016: ("北海道と東北に台風が集中", "Typhoons hit the north: Hokkaido and Tohoku"),
    2019: ("首都圏を2つの台風が直撃", "Two typhoons hit the Tokyo area"),
    2025: ("最新のシーズン", "The latest full season"),
}
# Exhibition mode: two chapters of five storms, picked 13.11. from all seasons for one line top left, one through the
# middle, one far right and one half-central (plus one filling the remaining gap: Songda, Ma-On), with as little
# overlap as possible for the 45 mm wide puck lines.
# Every landfall is in reach with the measured TRAY_AT. Between the chapters the machine waits: smooth the sand,
# press 次へ / Next.
CHAPTERS = (
    ((1994, "Brendan"), (2004, "Songda"), (2006, "Wukong"), (2017, "Noru"), (2019, "Faxai")),
    ((1996, "Kirk"), (2004, "Megi"), (2011, "Ma-On"), (2019, "Francisco"), (2022, "Meari")),
)
# Exposure level 1-5 from score = approaches/year + 3 x landfalls/year (a landfall is the direct hit).
# ponytail: hand-set cut points chosen by the team, not an official JMA scale; change here if the partner disagrees.
LEVEL_CUTS = (2.5, 3.25, 4.25, 6.0)

REGION_JA = {"Hokkaido": "北海道", "Tohoku": "東北", "Kanto": "関東", "Chubu": "中部", "Kinki": "近畿",
             "Chugoku": "中国", "Shikoku": "四国", "Kyushu": "九州", "Okinawa": "沖縄・奄美"}
NEIGHBOURS = {"Hokkaido": ["Tohoku"], "Tohoku": ["Hokkaido", "Kanto", "Chubu"], "Kanto": ["Tohoku", "Chubu"],
              "Chubu": ["Tohoku", "Kanto", "Kinki"], "Kinki": ["Chubu", "Chugoku", "Shikoku"],
              "Chugoku": ["Kinki", "Shikoku", "Kyushu"], "Shikoku": ["Kinki", "Chugoku", "Kyushu"],
              "Kyushu": ["Chugoku", "Shikoku", "Okinawa"], "Okinawa": ["Kyushu"]}

# ---- Map projection: lon/lat -> machine mm (Mercator, as printed) ----
_A, _C = MAP_SCALE
_B, _D = MAP_OFFSET[0] - TRAY_AT[0], MAP_OFFSET[1] - TRAY_AT[1]


def merc(lat):
    return math.degrees(math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)))


def proj(lon, lat):
    return round(lon * _A + _B, 2), round(merc(lat) * _C + _D, 2)


# map window = everything the carriage reaches
LON0, LON1 = -_B / _A, (PLATE_W - _B) / _A
LAT0, LAT1 = (math.degrees(2 * math.atan(math.exp(math.radians((v - _D) / _C)))) - 90 for v in (0.0, PLATE_H))


(X0, Y0), (X1, Y1) = proj(LON0, LAT0), proj(LON1, LAT1)   # map frame in mm
CORNERS = [(X0, Y0), (X1, Y0), (X1, Y1), (X0, Y1)]
_W, _H = X1 - X0, Y1 - Y0
PERIM = 2 * (_W + _H)
_CU = [0.0, _W, _W + _H, 2 * _W + _H]                     # perimeter position of each corner


def clip(p, q):
    """Liang-Barsky: part of segment p->q (lon/lat) inside the map window, or None."""
    t0, t1 = 0.0, 1.0
    dx, dy = q[0] - p[0], q[1] - p[1]
    for pk, qk in ((-dx, p[0] - LON0), (dx, LON1 - p[0]), (-dy, p[1] - LAT0), (dy, LAT1 - p[1])):
        if pk == 0:
            if qk < 0:
                return None
        elif pk < 0:
            t0 = max(t0, qk / pk)
        else:
            t1 = min(t1, qk / pk)
    if t0 > t1:
        return None
    # return the original points when untouched, so consecutive pieces compare equal in clip_runs
    return (p if t0 == 0 else (p[0] + t0 * dx, p[1] + t0 * dy)), (q if t1 == 1 else (p[0] + t1 * dx, p[1] + t1 * dy))


def clip_runs(pts):
    """Split a track into pieces inside the window; pieces that cross the window edge end exactly on it."""
    runs = []
    for p, q in zip(pts, pts[1:]):
        c = clip(p, q)
        if not c:
            continue
        if runs and runs[-1][-1] == c[0]:
            runs[-1].append(c[1])
        else:
            runs.append([c[0], c[1]])
    return runs


def smooth(pts, passes=SMOOTH_PASSES):
    """Chaikin corner cutting; keeps both end points (so frame points stay on the frame)."""
    for _ in range(passes):
        out = [pts[0]]
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            out += [(.75 * ax + .25 * bx, .75 * ay + .25 * by), (.25 * ax + .75 * bx, .25 * ay + .75 * by)]
        pts = out + [pts[-1]]
    keep = [pts[0]]
    for p in pts[1:-1]:
        if math.dist(p, keep[-1]) >= MIN_SEG:
            keep.append(p)
    return [(round(x, 2), round(y, 2)) for x, y in keep + [pts[-1]]]


def on_frame(p, eps=0.05):
    x, y = p
    return (X0 - eps <= x <= X1 + eps and Y0 - eps <= y <= Y1 + eps and
            min(abs(x - X0), abs(x - X1), abs(y - Y0), abs(y - Y1)) <= eps)


def nearest_frame(p):
    x, y = min(max(p[0], X0), X1), min(max(p[1], Y0), Y1)
    return min([(X0, y), (X1, y), (x, Y0), (x, Y1)], key=lambda c: math.dist(c, p))


def _u(p):
    x, y = p
    if abs(y - Y0) < .1:
        return x - X0
    if abs(x - X1) < .1:
        return _W + y - Y0
    if abs(y - Y1) < .1:
        return _W + _H + X1 - x
    return 2 * _W + _H + Y1 - y


def along_frame(a, b):
    """Points to go from frame point a to frame point b the short way round the frame (a excluded)."""
    ua, ub = _u(a), _u(b)
    d = (ub - ua) % PERIM
    fwd = d <= PERIM / 2
    span = d if fwd else PERIM - d
    passed = sorted((((cu - ua) if fwd else (ua - cu)) % PERIM, c) for cu, c in zip(_CU, CORNERS))
    return [c for off, c in passed if 0 < off < span] + [b]


# ---- Data ----
def jst(iso):
    return (datetime.fromisoformat(iso) + timedelta(hours=9)).strftime("%Y-%m-%d %H:%M")


def load():
    tracks, ts_year = {}, {}
    with open(DATA / "storm_tracks_wp_1951-2026.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["LAT"] and r["LON"]:
                tracks.setdefault(r["SID"], []).append((float(r["LON"]), float(r["LAT"]), r["ISO_TIME"]))
            # JMA counts a typhoon (台風の発生) in the JST year it first reaches 34 kt
            if r["SID"] not in ts_year and r["TOKYO_WIND"] and float(r["TOKYO_WIND"]) >= 34:
                ts_year[r["SID"]] = int(jst(r["ISO_TIME"])[:4])
    with open(DATA / "storms.csv", newline="", encoding="utf-8") as f:
        storms = {r["SID"]: r for r in csv.DictReader(f)}
    # both from tools/regions.py: approach = JMA 台風 within 300 km of a region,
    # landfall = JMA 上陸 (centre reaches one of the four main islands while graded 台風)
    with open(DATA / "typhoon_regions.csv", newline="", encoding="utf-8") as f:
        expo = [(int(r["SEASON"]), r["REGION"], r["ANNAEHERUNG"] == "True", r["LANDFALL"] == "True")
                for r in csv.DictReader(f)]
    landfall = {}
    with open(DATA / "landfall_japan_jma.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            r.update(SEASON=r["YEAR"], WIND_KT=float(r["WIND_KT"]) if r["WIND_KT"] else None)
            landfall[r["SID"]] = r
    coast = []
    for feat in json.load(open(DATA / "japan_coast.geojson", encoding="utf-8"))["features"]:
        ring = feat["geometry"]["coordinates"][0]
        if len(ring) >= 4:
            step = max(1, len(ring) // 150)  # thin out for the screen
            coast.append([proj(lo, la) for lo, la in ring[::step]])
    shapes = {f["properties"]["region"]: [[proj(lo, la) for lo, la in poly[0]] for poly in f["geometry"]["coordinates"]]
              for f in json.load(open(DATA / "regions_japan.geojson", encoding="utf-8"))["features"]}
    return tracks, storms, landfall, expo, coast, shapes, ts_year


TRACKS, STORMS, LANDFALL, EXPO, COAST, SHAPES, TS_YEAR = load()
YEARS = sorted({int(r["SEASON"]) for r in LANDFALL.values()}, reverse=True)
LAST_FULL = max(int(s["SEASON"]) for s in STORMS.values()) - 1   # the current season is still running
N_SEASONS = LAST_FULL - FIRST_SEASON + 1


def region_stats():
    out = []
    for reg, ja in REGION_JA.items():
        near = sum(1 for y, g, a, _ in EXPO if g == reg and a and y <= LAST_FULL) / N_SEASONS
        land = sum(1 for y, g, _, l in EXPO if g == reg and l and y <= LAST_FULL)
        score = near + 3 * land / N_SEASONS
        out.append({"region": reg, "ja": ja, "near_per_year": round(near, 1), "landfalls": land,
                    "level": 1 + sum(score >= c for c in LEVEL_CUTS), "neighbours": NEIGHBOURS[reg],
                    "shape": SHAPES[reg]})
    return sorted(out, key=lambda r: (-r["level"], -r["near_per_year"]))


REGIONS = region_stats()


def jma_class(kt):
    return 0 if kt is None or kt < 64 else 1 if kt < 85 else 2 if kt < 105 else 3


def year_info(year):
    """Typhoons with landfall in Japan for one season, in time order, with machine paths."""
    out = []
    for sid, lf in LANDFALL.items():
        if int(lf["SEASON"]) != year:
            continue
        pts = TRACKS[sid]
        runs = [smooth([proj(lo, la) for lo, la in r]) for r in clip_runs([(lo, la) for lo, la, _ in pts])]
        land = proj(float(lf["LON"]), float(lf["LAT"]))
        cls = jma_class(lf["WIND_KT"])
        # landfall out of reach (some in Hokkaido): track drawn as far as it reaches, no landfall marker
        at = min(((j, k) for j, run in enumerate(runs) for k in range(len(run))),
                 key=lambda jk: math.dist(runs[jk[0]][jk[1]], land)) \
            if X0 <= land[0] <= X1 and Y0 <= land[1] <= Y1 and runs else None
        out.append({
            "sid": sid, "name": lf["NAME"].title(), "start": pts[0][2][:10], "end": pts[-1][2][:10],
            "landfall_jst": jst(lf["ISO_TIME"]), "region": lf["REGION"], "region_ja": REGION_JA[lf["REGION"]],
            "wind_ms": round(lf["WIND_KT"] * 0.5144) if lf["WIND_KT"] else None, "cls": cls,
            "runs": runs, "landfall": land, "landfall_at": at,
        })
    out.sort(key=lambda s: s["landfall_jst"])
    formed = sum(y == year for y in TS_YEAR.values())
    regions = {r: {"near": sum(1 for y, g, a, _ in EXPO if y == year and g == r and a),
                   "land": sum(1 for y, g, _, l in EXPO if y == year and g == r and l)} for r in REGION_JA}
    cap = RECOMMENDED.get(year)
    return {"year": year, "formed": formed, "landfalls": len(out), "storms": out, "regions": regions,
            "caption": cap, "partial": year > LAST_FULL}


def chapter_info(n):
    """Exhibition chapter n (1-based): its storms, each carrying the facts of its own season for the screen."""
    storms = []
    for y, name in CHAPTERS[n - 1]:
        info = year_info(y)
        s = next(s for s in info["storms"] if s["name"] == name)
        storms.append({**s, "facts": {k: info[k] for k in ("year", "formed", "landfalls", "regions", "caption", "partial")}})
    return {"chapter": n, "chapters": len(CHAPTERS), "storms": storms}


# ---- Paths for the machine: list of (x, y, feed, storm_index) ----
def year_moves(info, start=(0.0, 0.0)):
    moves, pos = [], start

    def go(pts, f, i):
        nonlocal pos
        moves.extend((x, y, f, i) for x, y in pts)
        if pts:
            pos = pts[-1]

    for i, s in enumerate(info["storms"]):
        k_run, k = s["landfall_at"] or (None, None)
        for j, run in enumerate(s["runs"]):
            entry = run[0] if on_frame(run[0]) else nearest_frame(run[0])
            if not on_frame(pos):
                go([nearest_frame(pos)], TRAVEL_F, i)       # step onto the frame (only from outside the map)
            go(along_frame(pos, entry), TRAVEL_F, i)
            if entry != run[0]:
                go([run[0]], DRAW_F, i)                      # short stub if the storm was born inside the map
            if j == k_run and k == 0:
                go([run[0]], 0, i)                           # landfall right where the track enters
            for k2, p in enumerate(run[1:], 1):
                go([p], DRAW_F, i)
                if j == k_run and k2 == k:
                    go([p], 0, i)                            # feed 0 = landfall marker, nothing is sent
            # always back out through its own groove: the frame runs close to Japan, so a travel line
            # from the exit round to the next entry would read as another track. Travel stays on the entry side.
            go(run[-2::-1] + ([entry] if entry != run[0] else []), RETRACE_F, i)
    return moves


def wipe_moves(start=(0.0, 0.0)):
    """Rows along X over the whole plate, bottom to top: smooths the sand into raked lines."""
    moves, y, right = [(0.0, 0.0, TRAVEL_F, 0)], 0.0, True
    while y <= PLATE_H:
        moves.append((PLATE_W if right else 0.0, y, WIPE_F, 0))
        y += WIPE_SPACING
        if y <= PLATE_H:
            moves.append((PLATE_W if right else 0.0, y, WIPE_F, 0))
        right = not right
    return moves


def times(moves, start):
    """Cumulative seconds after each move."""
    t, (x, y), out = 0.0, start, []
    for nx, ny, f, _ in moves:
        t += math.hypot(nx - x, ny - y) / (f / 60) if f else 0.0
        out.append(t)
        x, y = nx, ny
    return out


def duration_min(moves, start=(0.0, 0.0)):
    return round(times(moves, start)[-1] / 60, 1) if moves else 0.0


# ---- Machine (USB) or simulation ----
class Machine:
    def __init__(self, sim):
        self.sim, self.ser = sim, None
        self.pos = (0.0, 0.0)
        self.status = {"running": False, "job": None, "storm": None, "progress": 0, "x": 0, "y": 0,
                       "remaining_s": 0, "loop": False, "landfall": False, "waiting": False, "mode": "sim" if sim else "usb", "message": ""}
        self.stop_flag = False
        self.gcode, self.sent = deque(maxlen=40), 0   # live console: [n, line, ms until "ok"]
        if not sim:
            self.connect()

    def connect(self):
        import serial
        ports = sorted(glob.glob("/dev/cu.usbmodem*") + glob.glob("/dev/cu.usbserial*")
                       + glob.glob("/dev/cu.wchusbserial*"))
        if not ports:
            sys.exit("No Arduino found. Is the USB cable plugged in? Otherwise start with --sim.")
        self.ser = serial.Serial(ports[0], 115200, timeout=1)
        time.sleep(2.5)  # Arduino resets when the port opens
        self.ser.reset_input_buffer()
        # The Arduino forgets its position on every reset, so tell it where the carriage is.
        if "--corner" in sys.argv or not POS_FILE.exists():
            self.pos, where = (-STOP_GAP_X, -STOP_GAP_Y), "スタート角 start corner"
        else:
            self.pos, where = tuple(json.loads(POS_FILE.read_text())), "前回の位置 last position"
        self.send(f"G92 X{self.pos[0]:.2f} Y{self.pos[1]:.2f}")
        self.save_pos()
        self.status.update(x=self.pos[0], y=self.pos[1],
                           message=f"接続 Connected: {ports[0]}, {where} X{self.pos[0]:.1f} Y{self.pos[1]:.1f}")

    def save_pos(self):
        POS_FILE.write_text(json.dumps(list(self.pos)))

    def send(self, line, sim_s=0.0):
        self.sent += 1
        entry = [self.sent, line, None]
        self.gcode.append(entry)
        t0 = time.time()
        if self.sim:
            time.sleep(sim_s)
            entry[2] = round(sim_s * 1000)
            return
        self.ser.write((line + "\n").encode())
        end = time.time() + 120
        while time.time() < end:
            r = self.ser.readline().decode(errors="replace").strip()
            if r.startswith("ok"):
                entry[2] = round((time.time() - t0) * 1000)
                return
            if r.startswith("error"):
                raise RuntimeError(r)
        raise RuntimeError("No answer from the Arduino")

    def run(self, jobs, loop=False):
        """jobs: list of (name, make_moves(pos)). loop=True marks the exhibition run (visitor view in the UI)."""
        if self.status["running"]:
            return False
        self.stop_flag = self.next_flag = False
        self.status.update(running=True, loop=loop, message="")
        threading.Thread(target=self._run, args=(jobs, loop), daemon=True).start()
        return True

    def _run(self, jobs, loop):
        st = self.status
        new = not LOG.exists()
        with open(os.devnull if self.sim else LOG, "a", newline="") as log:
            w = csv.writer(log)
            if new and not self.sim:
                w.writerow(["time", "job", "storm", "x_mm", "y_mm", "mm_per_min"])
            try:
                for name, make in jobs:
                    if self.stop_flag:
                        break
                    if make is None:  # chapter break: wait until the sand is smoothed and Next is pressed
                        st.update(job=name, waiting=True, progress=0, remaining_s=0)
                        self.next_flag = False
                        while not (self.next_flag or self.stop_flag):
                            time.sleep(0.2)
                        st["waiting"] = False
                        continue
                    self._job(name, make(self.pos), w, log)
            except Exception as e:  # show machine errors in the interface instead of crashing
                st["message"] = f"エラー Error: {e}"
        if self.stop_flag:
            st["message"] = "停止しました Stopped"
        st.update(running=False, remaining_s=0)

    def _job(self, name, moves, w, log):
        st = self.status
        moves = [(x, y, min(round(f * SPEED), MAX_F), i) for x, y, f, i in moves]
        tt = times(moves, self.pos)
        speed = SIM_FACTOR if self.sim else 1
        st.update(job=name, storm=0, progress=0)
        for k, (x, y, f, i) in enumerate(moves):
            if self.stop_flag:
                return
            if f == 0:  # landfall marker: no stop, only the screen shows it for a while
                st.update(landfall=True, storm=i)
                lf_end = time.time() + LANDFALL_SHOW_S / speed
                continue
            if st["landfall"] and time.time() > lf_end:
                st["landfall"] = False
            self.send(f"G1 X{x:.2f} Y{y:.2f} F{f}",
                      math.hypot(x - self.pos[0], y - self.pos[1]) / (f / 60) / speed)
            self.pos = (x, y)
            if not self.sim:  # log + remember only moves the machine has confirmed
                w.writerow([time.strftime("%Y-%m-%d %H:%M:%S"), name, i, x, y, f])
                log.flush()
                self.save_pos()
            st.update(x=x, y=y, storm=i, progress=round(100 * (k + 1) / len(moves)),
                      remaining_s=round((tt[-1] - tt[k]) / speed))
        st["landfall"] = False


def year_job(y):
    return (f"year:{y}", lambda pos: year_moves(year_info(y), pos))


def chapter_job(n):
    return (f"set:{n}", lambda pos: year_moves(chapter_info(n), pos))


def exhibition_jobs():
    jobs = []
    for n in range(1, len(CHAPTERS) + 1):
        jobs += ([("wait", None)] if jobs else []) + [chapter_job(n)]
    return jobs


def wipe_job():
    return ("wipe", wipe_moves)


# ---- Web interface ----
def make_handler(machine):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def reply(self, obj, ctype="application/json"):
            body = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def year_arg(self):
            try:
                y = int(parse_qs(urlparse(self.path).query).get("y", [YEARS[0]])[0])
            except ValueError:
                y = YEARS[0]
            return y if y in YEARS else YEARS[0]

        def do_GET(self):
            p = urlparse(self.path).path
            if p == "/":
                self.reply((HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
            elif p == "/api/init":
                self.reply({"plate": [PLATE_W, PLATE_H], "frame": [X0, Y0, X1, Y1],
                            "window": [LON0, LON1, LAT0, LAT1], "proj": [_A, _B, _C, _D], "coast": COAST, "years": YEARS,
                            "recommended": list(RECOMMENDED), "chapters": CHAPTERS, "mode": machine.status["mode"],
                            "since": FIRST_SEASON, "speed": SPEED,
                            "port": machine.ser.port if machine.ser else "sim", "until": LAST_FULL, "regions": REGIONS})
            elif p == "/api/year":
                info = year_info(self.year_arg())
                info["duration_min"] = duration_min(year_moves(info, machine.pos), machine.pos)
                self.reply(info)
            elif p == "/api/chapter":
                try:
                    n = int(parse_qs(urlparse(self.path).query).get("n", ["1"])[0])
                except ValueError:
                    n = 1
                self.reply(chapter_info(min(max(n, 1), len(CHAPTERS))))
            elif p == "/api/status":
                self.reply({**machine.status, "gcode": list(machine.gcode)})
            else:
                self.send_error(404)

        def do_POST(self):
            p = urlparse(self.path).path
            if p == "/api/start":
                self.reply({"ok": machine.run([year_job(self.year_arg())])})
            elif p == "/api/park":  # straight back to the start corner (bottom left)
                self.reply({"ok": machine.run([("park", lambda pos: [(0.0, 0.0, TRAVEL_F, 0)])])})
            elif p == "/api/wipe":
                self.reply({"ok": machine.run([wipe_job()])})
            elif p == "/api/loop":
                self.reply({"ok": machine.run(exhibition_jobs(), loop=True)})
            elif p == "/api/next":  # chapter break: sand is smooth, go on
                machine.next_flag = True
                self.reply({"ok": True})
            elif p == "/api/stop":
                machine.stop_flag = True
                self.reply({"ok": True})
            else:
                self.send_error(404)
    return H


def selftest():
    # geometry
    assert along_frame((X0, Y0), (X1, Y1)) in ([(X1, Y0), (X1, Y1)], [(X0, Y1), (X1, Y1)])
    assert along_frame((X0 + 10, Y0), (X0 + 20, Y0)) == [(X0 + 20, Y0)]
    assert along_frame((X0 + 5, Y0), (X0, Y0 + 5)) == [(X0, Y0), (X0, Y0 + 5)]
    assert clip_runs([(LON0 - 5, 35.0), (LON0 + 5, 35.0), (LON0 + 6, 36.0)])[0][0] == (LON0, 35.0)  # enters on the frame

    info = year_info(2019)
    names = [s["name"] for s in info["storms"]]
    assert names == ["Nari", "Francisco", "Krosa", "Faxai", "Hagibis"], names
    global TRAVEL_F
    real_travel, TRAVEL_F = TRAVEL_F, -1   # retrace may run at the travel feed: mark travel moves for the checks
    try:
        tagged19 = year_moves(info)
        tagged_ex = {f"chapter {n}": year_moves(chapter_info(n)) for n in range(1, len(CHAPTERS) + 1)}
    finally:
        TRAVEL_F = real_travel
    moves = year_moves(info)
    assert all(0 <= x <= PLATE_W and 0 <= y <= PLATE_H for x, y, *_ in moves)
    assert all(on_frame((x, y)) for x, y, f, _ in tagged19[1:] if f == -1), "travel must stay on the frame"
    w = wipe_moves()
    assert all(0 <= x <= PLATE_W and 0 <= y <= PLATE_H for x, y, *_ in w)

    total = [year_moves(year_info(y)) for y in YEARS]
    assert all(all(0 <= x <= PLATE_W and 0 <= y <= PLATE_H for x, y, *_ in m) for m in total)
    worst = max(YEARS, key=lambda y: duration_min(year_moves(year_info(y))))
    print(f"Self-test ok: 2019 -> {names}, {len(moves)} moves, ~{duration_min(moves)} min; "
          f"smoothing ~{duration_min(w)} min; {len(YEARS)} seasons with landfall, {len(LANDFALL)} landfalls; "
          f"longest season {worst}: {duration_min(year_moves(year_info(worst)))} min")
    assert [r["level"] for r in REGIONS] == sorted((r["level"] for r in REGIONS), reverse=True)
    assert set(year_info(2019)["regions"]) == set(REGION_JA)
    # exhibition years: travel off the bottom edge runs close to Japan and reads like a track, so report it
    for y, m in tagged_ex.items():
        p, off = (0.0, 0.0), 0.0
        for x, yy, f, _ in m:
            if f == -1 and not (abs(yy - Y0) < .1 and abs(p[1] - Y0) < .1):
                off += math.dist(p, (x, yy))
            p = (x, yy)
        print(f"Exhibition {y}: travel off the bottom edge {off:.0f} mm")
    assert all(sum(f == 0 for *_, f, _ in year_moves(year_info(y))) == sum(bool(s["landfall_at"]) for s in year_info(y)["storms"])
               for y in YEARS), "one landfall marker per reachable landfall"
    assert sum(bool(s["landfall_at"]) for y in YEARS for s in year_info(y)["storms"]) >= 136, "landfalls in reach"
    for n in range(1, len(CHAPTERS) + 1):  # every chosen storm exists, starts on the frame and its landfall is in reach
        ch = chapter_info(n)
        assert len(ch["storms"]) == len(CHAPTERS[n - 1]) and all(s["landfall_at"] and on_frame(s["runs"][0][0]) for s in ch["storms"])
        print(f"Chapter {n}: {[s['name'] for s in ch['storms']]}, ~{duration_min(year_moves(ch))} min")
    assert [j[0] for j in exhibition_jobs()] == ["set:1", "wait", "set:2"]
    print("Levels:", {r["region"]: (r["level"], r["near_per_year"], r["landfalls"]) for r in REGIONS})


if __name__ == "__main__":
    if "--test" in sys.argv:
        selftest()
        sys.exit()
    m = Machine(sim="--sim" in sys.argv)
    port = 8765
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(m))
    print(f"Open http://localhost:{port}  (quit: Ctrl+C)")
    if "--no-browser" not in sys.argv:
        webbrowser.open(f"http://localhost:{port}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
