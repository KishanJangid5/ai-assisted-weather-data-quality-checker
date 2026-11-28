"""Time integrity, done first because every later check compares stations at the
same moment: re-sent rows, the logger clock against GPS time, the sun as a second
clock, and missing data."""
import statistics as st
from bisect import bisect_left
from collections import defaultdict
from datetime import datetime, timedelta

from . import config as C
from .flags import Flag, fmt, span
from .solar import solar_noon_minutes


def round_to(t: datetime, minutes: int) -> datetime:
    base = datetime(t.year, t.month, t.day)
    m = (t - base).total_seconds() / 60
    return base + timedelta(minutes=round(m / minutes) * minutes)


def describe_offset(sec: float):
    """sec = logger minus true time. Returns ('6 h', 'behind')."""
    a = abs(sec)
    h = int(a // 3600)
    m = int(round((a - h * 3600) / 60))
    if m == 60:
        h, m = h + 1, 0
    txt = ((f"{h} h " if h else "") + (f"{m} min" if m else "")).strip() or f"{a:.0f} s"
    return txt, ("ahead of" if sec > 0 else "behind")


def find_replays(rows):
    """Rows that repeat an earlier row exactly (same timestamp, same values) - a re-sent block."""
    first, replays = {}, []
    for r in rows:
        if r.ts in first and first[r.ts] == r.v:
            replays.append(r)
        else:
            first.setdefault(r.ts, r.v)
    return replays


def split_epochs(times):
    """Index ranges over which time keeps increasing; a backward step starts a new epoch."""
    runs, s = [], 0
    for i in range(1, len(times)):
        if times[i] <= times[i - 1]:
            runs.append((s, i))
            s = i
    runs.append((s, len(times)))
    return runs


class GpsClock:
    """Logger-minus-GPS offset, organised by clock epoch and constant-offset segment."""

    def __init__(self, fixes):
        pts = [(f.logger_ts, (f.logger_ts - f.gps_dt).total_seconds()) for f in fixes
               if f.kind == "RMC" and f.checksum_ok and f.valid and f.gps_dt is not None]
        self.epochs = []      # list of dicts: times, offsets, seg_id, segs[{median, n, lo, hi, t0, t1}]
        for a, b in split_epochs([p[0] for p in pts]):
            chunk = pts[a:b]
            segs, cur = [], []
            for t, o in chunk:
                if cur and abs(o - cur[-1][1]) > C.GPS_SEGMENT_JUMP_S:
                    segs.append(cur)
                    cur = []
                cur.append((t, o))
            if cur:
                segs.append(cur)
            segs = [s for s in segs if len(s) >= 3] or segs   # a lone odd sentence is noise
            ep = {"times": [], "offs": [], "seg": [], "segs": []}
            for k, s in enumerate(segs):
                offs = [o for _, o in s]
                ep["segs"].append({"median": st.median(offs), "n": len(s), "lo": min(offs),
                                   "hi": max(offs), "t0": s[0][0], "t1": s[-1][0]})
                for t, o in s:
                    ep["times"].append(t)
                    ep["offs"].append(o)
                    ep["seg"].append(k)
            if ep["times"]:
                self.epochs.append(ep)

    def usable(self):
        return bool(self.epochs)

    def offset(self, epoch_idx: int, t: datetime):
        """(offset_seconds, segment_index) for logger time t within a GPS epoch."""
        ep = self.epochs[epoch_idx]
        times = ep["times"]
        i = bisect_left(times, t)
        js = [j for j in (i - 1, i) if 0 <= j < len(times)]
        j = min(js, key=lambda j: abs((times[j] - t).total_seconds()))
        seg = ep["segs"][ep["seg"][j]]
        if seg["hi"] - seg["lo"] <= C.GPS_SEGMENT_JUMP_S:
            return seg["median"], ep["seg"][j]
        # drifting clock: interpolate between the two surrounding fixes of the same segment
        if 0 < i < len(times) and ep["seg"][i - 1] == ep["seg"][i]:
            t0, t1 = times[i - 1], times[i]
            o0, o1 = ep["offs"][i - 1], ep["offs"][i]
            w = (t - t0).total_seconds() / max(1.0, (t1 - t0).total_seconds())
            return o0 + w * (o1 - o0), ep["seg"][j]
        return ep["offs"][j], ep["seg"][j]

    def match_epochs(self, data_epochs, data_times):
        """Pair each data epoch with a GPS epoch: by order when the counts agree,
        otherwise by the biggest overlap in logger time."""
        if not self.epochs:
            return [None] * len(data_epochs)
        if len(self.epochs) == len(data_epochs):
            return list(range(len(data_epochs)))
        out = []
        for k, (a, b) in enumerate(data_epochs):
            d0, d1 = data_times[a], data_times[b - 1]
            best, best_ov = None, None
            for g, ep in enumerate(self.epochs):
                g0, g1 = ep["times"][0], ep["times"][-1]
                ov = (min(d1, g1) - max(d0, g0)).total_seconds()
                key = (ov, -abs(g - k))
                if best_ov is None or key > best_ov:
                    best, best_ov = g, key
            out.append(best)
        return out


def correct_times(station, rows, fixes):
    """Map each row to true UTC. Returns (pairs [(row, true_ts)], flags, info)."""
    flags, info = [], {"gps_used": False, "clock_segments": []}
    iv = station.interval
    replays = find_replays(rows)
    replay_idx = {r.idx for r in replays}
    if replays:
        blocks, cur = [], [replays[0]]
        for r in replays[1:]:
            if r.idx == cur[-1].idx + 1:
                cur.append(r)
            else:
                blocks.append(cur)
                cur = [r]
        blocks.append(cur)
        for b in blocks:
            after = rows[b[0].idx - 1].ts if b[0].idx > 0 else None
            where = f" (re-sent after the row stamped {fmt(after)})" if after else ""
            flags.append(Flag(station.id, "all", b[0].ts, b[-1].ts, "duplicate rows (re-sent block)", "correct",
                              f"{len(b)} rows from {fmt(b[0].ts)} to {fmt(b[-1].ts)} appear twice with identical "
                              f"values{where}; drop the second copy.", "replay"))
    kept = [r for r in rows if r.idx not in replay_idx]
    times = [r.ts for r in kept]
    epochs = split_epochs(times)
    clock = GpsClock(fixes)
    match = clock.match_epochs(epochs, times)
    info["gps_used"] = clock.usable()
    pairs = []
    seg_rows = defaultdict(list)       # (gps epoch, segment) -> rows corrected with it
    unmatched_epochs = []
    for k, (a, b) in enumerate(epochs):
        g = match[k]
        if g is None:
            unmatched_epochs.append(k)
            for r in kept[a:b]:
                pairs.append((r, r.ts))
            continue
        for r in kept[a:b]:
            off, seg = clock.offset(g, r.ts)
            if abs(off) >= C.CLOCK_TOL_S:
                true = round_to(r.ts - timedelta(seconds=off), iv)
                seg_rows[(g, seg)].append((r, true, off))
            else:
                true = r.ts
            pairs.append((r, true))
    for (g, s), lst in seg_rows.items():
        segd = clock.epochs[g]["segs"][s]
        txt, rel = describe_offset(segd["median"])
        drift = segd["hi"] - segd["lo"] > C.GPS_SEGMENT_JUMP_S
        how = (f"add {txt}" if segd["median"] < 0 else f"subtract {txt}")
        if drift:
            how = "shift each row by the GPS offset interpolated between fixes"
            txt = f"{describe_offset(segd['lo'])[0]} to {describe_offset(segd['hi'])[0]}"
        note = (f"GPS time shows the logger clock {txt} {rel} UTC ({segd['n']} GPS fixes agree); "
                f"{how} to the rows stamped {fmt(lst[0][0].ts)} to {fmt(lst[-1][0].ts)}.")
        flags.append(Flag(station.id, "all", lst[0][1], lst[-1][1], f"logger clock {txt} {rel} UTC",
                          "correct", note, "clock"))
        info["clock_segments"].append({"start": lst[0][1], "end": lst[-1][1], "offset_s": segd["median"],
                                       "raw_start": lst[0][0].ts, "raw_end": lst[-1][0].ts})
    info["epochs"] = len(epochs)
    info["unmatched_epochs"] = [(kept[epochs[k][0]].ts, kept[epochs[k][1] - 1].ts, epochs[k]) for k in unmatched_epochs]
    info["kept"] = kept
    return pairs, flags, info


def build_series(station, pairs):
    """true_ts -> values. A second, different record for the same true time is a conflict."""
    series, conflicts = {}, []
    for r, t in pairs:
        if t in series:
            if series[t] != r.v:
                conflicts.append(t)
            continue
        series[t] = r.v
    flags = []
    if conflicts:
        conflicts.sort()
        flags.append(Flag(station.id, "all", conflicts[0], conflicts[-1], "conflicting records for the same time",
                          "exclude", f"{len(conflicts)} timestamps have two different records after clock "
                          f"correction; the first one was kept and the later ones should be dropped.", "conflict"))
    return series, flags


def find_gaps(station, times, net_start, net_end, gps_times=None):
    iv = timedelta(minutes=station.interval)
    flags = []
    pts = [net_start - iv] + sorted(times) + [net_end + iv]
    for a, b in zip(pts, pts[1:]):
        missing = (b - a).total_seconds() / 60 - station.interval
        if missing >= C.GAP_MIN_MINUTES:
            s, e = a + iv, b - iv
            n = int(round(missing / station.interval))
            extra = ""
            if gps_times is not None:
                quiet = not any(s <= g <= e for g in gps_times)
                if quiet and missing >= 180:
                    extra = (" The GPS log is silent for the same hours, so nothing reached us at all; if the "
                             "logger keeps a local copy these rows may still be recoverable.")
            flags.append(Flag(station.id, "all", s, e, "no data", "exclude",
                              f"No records for {span(missing)} ({n} rows missing).{extra}", "gap"))
    return flags


def daily_sun_centroids(series, interval, lon):
    """For each local solar day: GHI-weighted mean time minus solar noon, in minutes.
    Days are cut at local solar midnight, not UTC midnight: in the Americas the
    afternoon sun runs past 00:00 UTC and would otherwise leak into the next day."""
    by_day = defaultdict(list)
    shift = timedelta(minutes=4 * lon - interval / 2)   # interval end -> mid, UTC -> mean solar time
    for t, v in series.items():
        g = v.get("ghi_wm2")
        if g is None or g < 0:
            continue
        m = t + shift
        by_day[m.date()].append((m.hour * 60 + m.minute + m.second / 60, g))
    out = {}
    full = 0.8 * 1440 / interval
    for d, pts in by_day.items():
        w = sum(g for _, g in pts)
        if len(pts) < full or w <= 0:
            continue
        noon_mean_solar = solar_noon_minutes(d, lon) + 4 * lon
        out[d] = sum(m * g for m, g in pts) / w - noon_mean_solar
    return out


def network_sun_deltas(centroids):
    """centroids: sid -> {day: minutes}. Returns sid -> {day: station minus median of others}."""
    out = {}
    for sid, cd in centroids.items():
        out[sid] = {}
        for d, v in cd.items():
            others = [centroids[o][d] for o in centroids if o != sid and d in centroids[o]]
            if len(others) >= C.MIN_NEIGHBOURS:
                out[sid][d] = v - st.median(others)
    return out
