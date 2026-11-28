#!/usr/bin/env python3
"""Ridgeline data-pack checker.

    python check.py <pack_folder>            -> writes ./flags.csv
    python check.py <pack_folder> -o out.csv

Standard library only (Python 3.8+). The order of the stages matters:
time is fixed first, because every later check compares stations at the same
moment; single-station faults are found next and hidden from the neighbour
reference; the neighbour comparison runs last.
"""
import argparse
import os
import statistics as st
import sys
from collections import Counter, defaultdict
from datetime import timedelta

from qc import config as C
from qc.flags import Flag, consolidate, fmt, write_csv
from qc.io import CHANNELS, Station, load_stations, read_data, read_gps, station_ids
from qc.metadata import check_metadata
from qc.neighbours import (check_ghi, check_humidity, check_pressure, check_rain, check_temperature,
                           check_wind, elevation_keeps)
from qc.single import single_station
from qc.timecheck import (build_series, correct_times, daily_sun_centroids, describe_offset, find_gaps,
                          network_sun_deltas, round_to)


def build_net(series_by):
    net = {ch: defaultdict(dict) for ch in CHANNELS}
    for sid, ser in series_by.items():
        for t, v in ser.items():
            for ch in CHANNELS:
                net[ch][t][sid] = v.get(ch)
    return net


def neighbour_pass(series, masked, stations, net_ref):
    out = []
    for sid in series:
        stn, ser = stations[sid], masked[sid]
        iv = timedelta(minutes=stn.interval)
        out += check_pressure(stn, ser, net_ref, stations, iv)
        out += check_wind(stn, ser, net_ref, iv)
        out += check_temperature(stn, ser, net_ref, stations, iv)
        out += check_humidity(stn, series[sid], net_ref, iv)   # own impossible values are evidence here
        out += check_rain(stn, ser, net_ref, iv)
        out += check_ghi(stn, ser, net_ref, iv)
        out += elevation_keeps(stn, ser, net_ref, stations)
    return out


def run(pack, out_path, quiet=False):
    say = (lambda *a: None) if quiet else print
    stations = load_stations(pack)
    ids = station_ids(pack, stations)
    flags = []
    if not ids:
        sys.exit(f"No stations found in {pack} (expected stations.csv and data/*.csv).")
    raw, gps, series, tinfo = {}, {}, {}, {}

    # ---- 1. load + time --------------------------------------------------
    for sid in ids:
        st_ = stations.get(sid)
        rows, unreadable = read_data(pack, sid)
        if st_ is None:
            st_ = stations[sid] = Station(sid, "", None, None, None, 10)
            flags.append(Flag(sid, "metadata", rows[0].ts if rows else None, rows[-1].ts if rows else None,
                              "station missing from stations.csv", "keep",
                              "There is a data file but no stations.csv row, so position-based checks were "
                              "skipped.", "meta"))
        if rows is None or not rows:
            say(f"  {sid}: no data file")
            continue
        if unreadable:
            flags.append(Flag(sid, "all", rows[0].ts, rows[-1].ts, "unreadable rows", "exclude",
                              f"{unreadable} rows have a timestamp that could not be read and were skipped.", "bad"))
        raw[sid] = rows
        gps[sid] = read_gps(pack, sid)
        pairs, f_, info = correct_times(st_, rows, gps[sid])
        flags += f_
        ser, f2 = build_series(st_, pairs)
        flags += f2
        series[sid], tinfo[sid] = ser, info
    flags = [f for f in flags if f.start is not None]
    if not series:
        sys.exit("No readable data.")

    # ---- 2. the sun as a second clock --------------------------------------
    cent = {sid: daily_sun_centroids(series[sid], stations[sid].interval, stations[sid].lon)
            for sid in series if stations[sid].lon is not None}
    deltas = network_sun_deltas(cent)
    for sid, info in tinfo.items():
        lon = stations[sid].lon
        if lon is None:
            continue
        # add the sun's opinion to each GPS clock correction
        for seg in info["clock_segments"]:
            rawser = {r.ts: r.v for r in info["kept"] if seg["raw_start"] <= r.ts <= seg["raw_end"]}
            rc = daily_sun_centroids(rawser, stations[sid].interval, lon)
            ds = [rc[d] - st.median(cent[o][d] for o in cent if o != sid and d in cent[o])
                  for d in rc if sum(1 for o in cent if o != sid and d in cent[o]) >= C.MIN_NEIGHBOURS]
            if ds:
                dm = st.median(ds)
                if abs(dm - seg["offset_s"] / 60) <= 30:
                    for f in flags:
                        if f.station_id == sid and f.kind == "clock" and f.start == seg["start"]:
                            txt, _ = describe_offset(dm * 60)
                            f.note += (f" Independently, the daily sunlight peak in those rows comes {txt} "
                                       f"{'early' if dm < 0 else 'late'} against the other stations.")
        # no GPS for some clock epoch: fall back on the sun
        for t_a, t_b, (a, b) in info["unmatched_epochs"]:
            rows = info["kept"][a:b]
            rc = daily_sun_centroids({r.ts: r.v for r in rows}, stations[sid].interval, lon)
            ds = [rc[d] - st.median(cent[o][d] for o in cent if o != sid and d in cent[o])
                  for d in rc if sum(1 for o in cent if o != sid and d in cent[o]) >= C.MIN_NEIGHBOURS]
            if len(ds) >= 2 and abs(st.median(ds)) >= C.SOLAR_DELTA_MIN:
                off_min = round(st.median(ds) / 30) * 30
                txt, rel = describe_offset(off_min * 60)
                fixed = {}
                for r in rows:
                    fixed[round_to(r.ts - timedelta(minutes=off_min), stations[sid].interval)] = r.v
                for t in [r.ts for r in rows]:
                    series[sid].pop(t, None)
                series[sid].update(fixed)
                flags.append(Flag(sid, "all", min(fixed), max(fixed), f"logger clock about {txt} {rel} UTC",
                                  "correct", f"No usable GPS for these rows, but the daily sunlight peak comes "
                                  f"{txt} {'early' if off_min < 0 else 'late'} against the other stations; "
                                  f"shift the rows stamped {fmt(t_a)} to {fmt(t_b)} by {txt}.", "clock"))
    # anything still out of step with the sun after the corrections?
    cent = {sid: daily_sun_centroids(series[sid], stations[sid].interval, stations[sid].lon)
            for sid in series if stations[sid].lon is not None}
    # a wrong clock is wrong every day; clouds move the sunlight peak on odd days only,
    # so ask for at least three days in a row, all off in the same direction
    for sid, dd in network_sun_deltas(cent).items():
        days = sorted(dd)
        run = []
        for d in days + [None]:
            ok = d is not None and abs(dd[d]) >= C.SOLAR_DELTA_MIN and (
                not run or ((d - run[-1]).days == 1 and dd[d] * dd[run[-1]] > 0))
            if ok:
                run.append(d)
                continue
            if len(run) >= 3:
                med = st.median(dd[x] for x in run)
                txt, _ = describe_offset(med * 60)
                rows = [t for t in series[sid] if run[0] <= t.date() <= run[-1]]
                flags.append(Flag(sid, "all", min(rows), max(rows), "sunlight peaks at the wrong time",
                                  "exclude", f"On {len(run)} days in a row the sunlight peak is {txt} "
                                  f"{'early' if med < 0 else 'late'} against the other stations; the clock or "
                                  f"the longitude is wrong and GPS did not explain it.", "sun"))
            run = [d] if d is not None and abs(dd[d]) >= C.SOLAR_DELTA_MIN else []

    # ---- 3. gaps and metadata ---------------------------------------------
    net_start = min(min(s) for s in series.values())
    net_end = max(max(s) for s in series.values())
    for sid, ser in series.items():
        gt = None
        if gps[sid]:
            gt =[f.gps_dt for f in gps[sid] if f.gps_dt is not None and f.checksum_ok]
        flags += find_gaps(stations[sid], list(ser), net_start, net_end, gt)
        flags += check_metadata(stations[sid], gps[sid], ser)

    # ---- 4. single-station checks; their faults are hidden from the neighbours
    net = build_net(series)
    masked = {}
    for sid_, ser_ in series.items():
        masked[sid_] = {}
        for t_, v_ in ser_.items():
            masked[sid_][t_] = dict(v_)
    for sid, ser in series.items():
        f_, mask = single_station(stations[sid], ser, net)
        flags += f_
        for ch, ts in mask.items():
            for t in ts:
                masked[sid][t][ch] = None
    net_m = build_net(masked)

    # ---- 5. neighbour comparison, twice ------------------------------------
    # Pass 1 finds faults; pass 2 repeats every check with pass-1 faults removed from
    # the REFERENCE, so that two faulty neighbours cannot make a good station look bad.
    first = neighbour_pass(series, masked, stations, net_m)
    reference = {}
    for sid_, ser_ in masked.items():
        reference[sid_] = {}
        for t_, v_ in ser_.items():
            reference[sid_][t_] = dict(v_)
    for f in first:
        if f.action == "keep" or f.channel not in CHANNELS:
            continue
        for t_, v_ in reference[f.station_id].items():
            if f.start <= t_ <= f.end:
                v_[f.channel] = None
    flags += neighbour_pass(series, masked, stations, build_net(reference))

    flags = consolidate(flags)
    write_csv(flags, out_path)
    acts = Counter(f.action for f in flags)
    say(f"Checked {len(series)} stations, {sum(len(s) for s in series.values())} records "
        f"({fmt(net_start)} to {fmt(net_end)} UTC).")
    say(f"Wrote {len(flags)} flags to {out_path}: " + ", ".join(f"{acts[a]} {a}" for a in ("exclude", "correct", "keep")))
    return flags


def main():
    ap = argparse.ArgumentParser(description="Check a weather-station data pack and write flags.csv")
    ap.add_argument("pack", help="folder that contains stations.csv, data/ and gps/")
    ap.add_argument("-o", "--out", default="flags.csv", help="output file (default: ./flags.csv)")
    ap.add_argument("-q", "--quiet", action="store_true")
    a = ap.parse_args()
    if not os.path.isdir(a.pack):
        sys.exit(f"Not a folder: {a.pack}")
    run(a.pack, a.out, a.quiet)


if __name__ == "__main__":
    main()
