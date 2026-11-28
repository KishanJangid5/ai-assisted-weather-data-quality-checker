"""Make a copy of a data pack with NEW faults planted in parts of the data that
were clean, so we can check that the checker finds problems it has never seen.

    python tests/inject_faults.py <clean_pack> <output_folder>
"""
import csv
import math
import os
import shutil
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from qc.solar import elevation_deg  # noqa: E402

F = "%Y-%m-%d %H:%M"
P = lambda s: datetime.strptime(s, F)


def _read(path):
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    return rows[0], rows[1:]


def _write(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def _edit(pack, sid, fn):
    path = os.path.join(pack, "data", f"{sid}.csv")
    header, rows = _read(path)
    col = {c: i for i, c in enumerate(header)}
    rows = fn(rows, col)
    _write(path, header, rows)


def inject(src, dst):
    """Returns the list of faults we expect to be found: (station, channel, start, words-in-issue)."""
    if os.path.exists(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    expect = []

    # 1. S01 clock resets to UTC-2 at 2025-03-20 12:00 (data and GPS logger stamps)
    reset = P("2025-03-20 12:00")

    def clock(rows, col):
        out = []
        for r in rows:
            t = P(r[0])
            if t > reset:
                r = [(t - timedelta(hours=2)).strftime(F)] + r[1:]
            out.append(r)
        return out
    _edit(dst, "S01", clock)
    gp = os.path.join(dst, "gps", "S01.nmea")
    lines = open(gp, encoding="utf-8").read().splitlines()
    with open(gp, "w", encoding="utf-8") as fh:
        for ln in lines:
            ts, rest = ln.split(",", 1)
            t = datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")
            if t > reset:
                ts = (t - timedelta(hours=2)).strftime("%Y-%m-%d %H:%M:%S")
            fh.write(f"{ts},{rest}\n")
    expect.append(("S01", "all", P("2025-03-20 12:10"), "clock"))

    # 2. S08 pressure sensor swapped, reads 5 hPa low from 2025-03-25 06:00
    def pstep(rows, col):
        for r in rows:
            if P(r[0]) >= P("2025-03-25 06:00"):
                r[col["pressure_hpa"]] = f"{float(r[col['pressure_hpa']]) - 5:.1f}"
        return rows
    _edit(dst, "S08", pstep)
    expect.append(("S08", "pressure_hpa", P("2025-03-25 06:00"), "pressure"))

    # 3. S03 anemometer reports mph from 2025-03-10
    def mph(rows, col):
        for r in rows:
            if P(r[0]) >= P("2025-03-10 00:00"):
                r[col["wind_kmh"]] = f"{float(r[col['wind_kmh']]) / 1.609:.1f}"
        return rows
    _edit(dst, "S03", mph)
    expect.append(("S03", "wind_kmh", P("2025-03-10 00:00"), "wind"))

    # 4. S07 temperature frozen for 10 hours on 5 March
    def frozen(rows, col):
        v = None
        for r in rows:
            t = P(r[0])
            if P("2025-03-05 00:00") <= t <= P("2025-03-05 10:00"):
                v = v or r[col["temp_c"]]
                r[col["temp_c"]] = v
        return rows
    _edit(dst, "S07", frozen)
    expect.append(("S07", "temp_c", P("2025-03-05 00:00"), "stuck"))

    # 5. S03 humidity sensor saturated 20-22 March (dry days)
    def wet(rows, col):
        for i, r in enumerate(rows):
            if P("2025-03-20 00:00") <= P(r[0]) <= P("2025-03-22 00:00"):
                r[col["rh_pct"]] = str(100 + i % 4)
        return rows
    _edit(dst, "S03", wet)
    expect.append(("S03", "rh_pct", P("2025-03-20 00:00"), "humidity"))

    # 6. S05 re-sends 15 March at the end of the file
    def resend(rows, col):
        return rows + [list(r) for r in rows if r[0].startswith("2025-03-15")]
    _edit(dst, "S05", resend)
    expect.append(("S05", "all", P("2025-03-15 00:00"), "duplicate"))

    # 7. S02 loses 20 hours on 12 March (data and GPS)
    def hole(rows, col):
        return [r for r in rows if not (P("2025-03-12 00:00") <= P(r[0]) <= P("2025-03-12 20:00"))]
    _edit(dst, "S02", hole)
    gp = os.path.join(dst, "gps", "S02.nmea")
    lines = open(gp, encoding="utf-8").read().splitlines()
    with open(gp, "w", encoding="utf-8") as fh:
        for ln in lines:
            t = datetime.strptime(ln.split(",", 1)[0], "%Y-%m-%d %H:%M:%S")
            if not (P("2025-03-12 00:00") <= t <= P("2025-03-12 20:00")):
                fh.write(ln + "\n")
    expect.append(("S02", "all", P("2025-03-12 00:00"), "no data"))

    # 8. S07 longitude typed with two digits swapped on the install sheet
    sp = os.path.join(dst, "stations.csv")
    header, rows = _read(sp)
    for r in rows:
        if r[0] == "S07":
            r[3] = "-105.2012"
    _write(sp, header, rows)
    expect.append(("S07", "metadata", None, "position"))

    # 9. S03 rain gauge blocked 27 Mar - 1 Apr, then 20 mm dumped when cleaned
    def blocked(rows, col):
        for r in rows:
            t = P(r[0])
            if P("2025-03-27 00:00") <= t < P("2025-04-01 18:00"):
                r[col["rain_mm"]] = "0.0"
            if t in (P("2025-04-01 18:00"), P("2025-04-01 18:10")):
                r[col["rain_mm"]] = "10.0"
        return rows
    _edit(dst, "S03", blocked)
    expect.append(("S03", "rain_mm", P("2025-03-29 00:00"), "blocked"))
    expect.append(("S03", "rain_mm", P("2025-04-01 18:00"), "burst"))

    # 10. S08 radiation shield damaged from 28 March: sunshine warms the sensor
    stn = {r[0]: r for r in rows}
    lat, lon = float(stn["S08"][2]), float(stn["S08"][3])

    def shield(rows, col):
        for r in rows:
            t = P(r[0])
            if t >= P("2025-03-28 00:00"):
                g = float(r[col["ghi_wm2"]])
                r[col["temp_c"]] = f"{float(r[col['temp_c']]) + 0.004 * g:.1f}"
        return rows
    _edit(dst, "S08", shield)
    expect.append(("S08", "temp_c", P("2025-03-28 00:00"), "daytime"))

    # 11. S07 sunlight sensor covered for a day
    def covered(rows, col):
        for r in rows:
            t = P(r[0])
            if P("2025-03-12 14:00") <= t <= P("2025-03-12 23:00"):
                r[col["ghi_wm2"]] = "0"
        return rows
    _edit(dst, "S07", covered)
    expect.append(("S07", "ghi_wm2", P("2025-03-12 14:00"), "dark"))

    # 12. S06 writes an error code once
    def code(rows, col):
        for r in rows:
            if r[0] == "2025-03-03 04:00":
                r[col["temp_c"]] = "85.0"
        return rows
    _edit(dst, "S06", code)
    expect.append(("S06", "temp_c", P("2025-03-03 04:00"), "error"))
    return expect


if __name__ == "__main__":
    for e in inject(sys.argv[1], sys.argv[2]):
        print(e)
