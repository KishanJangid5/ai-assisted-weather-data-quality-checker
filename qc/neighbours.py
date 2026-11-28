"""Comparison with the rest of the network - the core of the checker.

Weather is shared across the region; a sensor fault is local. Each station is
compared with the MEDIAN of the other stations, so one bad station cannot spoil
the reference. Most checks look for a CHANGE in the station-minus-neighbours
difference (a step or a change of ratio) rather than for a difference itself,
because stations legitimately differ (height, exposure) but sensors that are
working do not suddenly change their relationship to the neighbours.
"""
import math
import statistics as st
from collections import defaultdict
from datetime import datetime, timedelta

from . import config as C
from .flags import Flag, fmt, span
from .metadata import standard_pressure
from .solar import elevation_deg


# ---------------------------------------------------------------- utilities
def best_split(x, min_seg):
    """Split point that best separates x into two different means (t statistic)."""
    n = len(x)
    if n < 2 * min_seg:
        return None
    p1, p2 = [0.0], [0.0]
    for v in x:
        p1.append(p1[-1] + v)
        p2.append(p2[-1] + v * v)
    best = None
    for k in range(min_seg, n - min_seg + 1):
        m1, m2 = p1[k] / k, (p1[n] - p1[k]) / (n - k)
        ss = (p2[k] - k * m1 * m1) + (p2[n] - p2[k] - (n - k) * m2 * m2)
        sd = math.sqrt(max(ss, 1e-12) / max(1, n - 2))
        t = abs(m2 - m1) / (sd * math.sqrt(1 / k + 1 / (n - k)))
        if best is None or t > best[0]:
            best = (t, k, m1, m2)
    return best


def change_points(x, min_seg, min_shift, t_min, depth=2):
    """Binary segmentation: indices where the mean of x changes by >= min_shift."""
    found = []

    def rec(a, b, d):
        if d == 0:
            return
        r = best_split(x[a:b], min_seg)
        if not r:
            return
        t, k, m1, m2 = r
        if abs(m2 - m1) >= min_shift and t >= t_min:
            found.append(a + k)
            rec(a, a + k, d - 1)
            rec(a + k, b, d - 1)

    rec(0, len(x), depth)
    return sorted(found)


def seg_means(x, splits):
    bounds = [0] + splits + [len(x)]
    return [(a, b, st.mean(x[a:b])) for a, b in zip(bounds, bounds[1:])]


def others(net, ch, t, sid):
    return {s: v for s, v in net[ch].get(t, {}).items() if s != sid and v is not None}


def hour_of(t):
    return t.replace(minute=0, second=0)


def solar_day(t, lon):
    return (t + timedelta(minutes=4 * (lon or 0))).date()


def abrupt(x, k, w, shift):
    """Is the change at index k abrupt (sensor) rather than gradual (weather)?"""
    a, b = x[max(0, k - w):k], x[k:k + w]
    if len(a) < w // 2 or len(b) < w // 2:
        return False
    return abs(st.mean(b) - st.mean(a)) >= C.ABRUPT_FRACTION * abs(shift)


def refine(series_diff, t_guess, window_rows, search_hours, iv):
    """Find the exact 10-min step near t_guess in a {t: diff} series."""
    best, best_t = None, t_guess
    t = t_guess - timedelta(hours=search_hours)
    while t <= t_guess + timedelta(hours=search_hours):
        before = [series_diff[t - iv * k] for k in range(1, window_rows + 1) if t - iv * k in series_diff]
        after = [series_diff[t + iv * k] for k in range(0, window_rows) if t + iv * k in series_diff]
        if len(before) >= window_rows // 2 and len(after) >= window_rows // 2:
            d = abs(st.mean(after) - st.mean(before))
            if best is None or d > best:
                best, best_t = d, t
        t += iv
    return best_t


# ---------------------------------------------------------------- pressure
def check_pressure(station, series, net, stations, iv):
    sid = station.id
    if station.elev is None:
        return []
    fac_s = standard_pressure(station.elev) / 1013.25
    diff = {}
    for t, v in series.items():
        p = v.get("pressure_hpa")
        o = others(net, "pressure_hpa", t, sid)
        o = {s: x for s, x in o.items() if stations.get(s) and stations[s].elev is not None}
        if p is None or len(o) < C.MIN_NEIGHBOURS:
            continue
        slp = [x / (standard_pressure(stations[s].elev) / 1013.25) for s, x in o.items()]
        diff[t] = p - st.median(slp) * fac_s          # in this station's own hPa
    return _step_flags(station, diff, iv, "pressure_hpa", C.PRESSURE_STEP_HPA, "hPa",
                       "pressure step (sensor swap or offset)", "pstep")


def _step_flags(station, diff, iv, ch, min_shift, unit, issue, kind):
    hours = defaultdict(list)
    for t, d in diff.items():
        hours[hour_of(t)].append(d)
    hk = sorted(hours)
    x = [st.mean(hours[h]) for h in hk]
    splits = change_points(x, min_seg=24, min_shift=min_shift, t_min=10)
    splits = [k for k in splits if abrupt(x, k, 6, st.mean(x[k:k + 24]) - st.mean(x[max(0, k - 24):k]))]
    if not splits:
        return []
    segs = seg_means(x, splits)
    ref = min(segs, key=lambda s: abs(s[2]))          # the level closest to the network is taken as right
    flags = []
    for a, b, m in segs:
        if abs(m - ref[2]) < min_shift:
            continue
        off = m - ref[2]
        # a sensor swap or offset shows up from one reading to the next; a front
        # passing does not. Require most of the step within two readings.
        edges = []
        if a > 0:
            edges.append(refine(diff, hk[a], 6, 3, iv))
        if b < len(hk):
            edges.append(refine(diff, hk[b], 6, 3, iv))
        sharp = True
        for e in edges:
            pre = [diff[e - iv * k] for k in (1, 2) if e - iv * k in diff]
            post = [diff[e + iv * k] for k in (0, 1) if e + iv * k in diff]
            if not pre or not post or abs(st.mean(post) - st.mean(pre)) < C.ABRUPT_FRACTION * abs(off):
                sharp = False
        if not sharp:
            continue
        t_start = refine(diff, hk[a], 6, 3, iv) if a > 0 else min(diff)
        t_end = refine(diff, hk[b], 6, 3, iv) - iv if b < len(hk) else max(diff)
        if a > 0:
            jump = f"jumps by {off:+.1f} {unit} between {fmt(t_start - iv)} and {fmt(t_start)} and stays there"
        else:
            jump = f"sits {off:+.1f} {unit} away from its later level until {fmt(t_end)}"
        flags.append(Flag(station.id, ch, t_start, t_end, issue, "correct",
                          f"Against the other stations (reduced to this height) the reading {jump} "
                          f"({m:+.1f} {unit} relative to them in this period, {ref[2]:+.1f} otherwise); subtract "
                          f"{off:.1f} {unit} from this period.", kind))
    return flags


# ---------------------------------------------------------------- wind
UNIT_FACTORS = [(3.6, "3.6, the number of km/h in one m/s: the new sensor is probably reporting m/s"),
                (1 / 3.6, "1/3.6: the sensor is probably reporting km/h into an m/s setting"),
                (1.609, "1.609, miles to km: the sensor is probably reporting mph"),
                (1.852, "1.852, knots to km/h: the sensor is probably reporting knots")]


def check_wind(station, series, net, iv):
    sid = station.id
    hs, hr = defaultdict(list), defaultdict(list)
    for t, v in series.items():
        w = v.get("wind_kmh")
        o = others(net, "wind_kmh", t, sid)
        if w is None or len(o) < C.MIN_NEIGHBOURS:
            continue
        hs[hour_of(t)].append(w)
        hr[hour_of(t)].append(st.median(o.values()))
    hk = [h for h in sorted(hs) if st.mean(hr[h]) >= 3]
    if len(hk) < 96:
        return []
    x = [math.log((st.mean(hs[h]) + 0.5) / (st.mean(hr[h]) + 0.5)) for h in hk]
    splits = change_points(x, min_seg=48, min_shift=math.log(C.WIND_RATIO_STEP), t_min=10)
    splits = [k for k in splits if abrupt(x, k, 12, st.mean(x[k:k + 48]) - st.mean(x[max(0, k - 48):k]))]
    if not splits:
        return []
    bounds = [0] + splits + [len(hk)]
    segs = []
    for a, b in zip(bounds, bounds[1:]):
        s_sum = sum(sum(hs[h]) for h in hk[a:b])
        r_sum = sum(sum(hr[h]) for h in hk[a:b])
        segs.append((a, b, s_sum / max(r_sum, 1e-6)))
    ref = min(segs, key=lambda s: abs(math.log(s[2])))
    flags = []
    tenmin = {}
    for t, v in series.items():
        o = others(net, "wind_kmh", t, sid)
        if v.get("wind_kmh") is not None and len(o) >= C.MIN_NEIGHBOURS:
            tenmin[t] = math.log((v["wind_kmh"] + 0.5) / (st.median(o.values()) + 0.5))
    all_t = sorted(series)
    for a, b, ratio in segs:
        factor = ref[2] / ratio
        if abs(math.log(factor)) < math.log(C.WIND_RATIO_STEP):
            continue
        t_start = refine(tenmin, hk[a], 18, 6, iv) if a > 0 else all_t[0]
        t_end = refine(tenmin, hk[b], 18, 6, iv) - iv if b < len(hk) else all_t[-1]
        unit = ""
        use = factor
        for f, why in UNIT_FACTORS:
            if abs(factor / f - 1) <= 0.08:
                unit, use = f" The factor is close to {why}.", f
        flags.append(Flag(station.id, "wind_kmh", t_start, t_end, "wind speed scale changed (sensor swap)",
                          "correct", f"Wind speed is {ratio:.2f}x the neighbours' median in this period but "
                          f"{ref[2]:.2f}x otherwise; multiply by {use:.2f}.{unit}", "wstep"))
    return flags


# ---------------------------------------------------------------- temperature
def check_temperature(station, series, net, stations, iv):
    sid = station.id
    if station.elev is None or station.lat is None:
        return []
    diff = {}
    for t, v in series.items():
        x = v.get("temp_c")
        o = others(net, "temp_c", t, sid)
        o = {s: y for s, y in o.items() if stations.get(s) and stations[s].elev is not None}
        if x is None or len(o) < C.MIN_NEIGHBOURS:
            continue
        adj = [y + C.LAPSE_C_PER_M * (stations[s].elev - station.elev) for s, y in o.items()]
        diff[t] = x - st.median(adj)
    days = defaultdict(lambda: {"day": [], "night": [], "all": [], "sun": []})
    for t, d in diff.items():
        e = elevation_deg(t - iv / 2, station.lat, station.lon)
        k = solar_day(t, station.lon)
        days[k]["all"].append(d)
        if e >= 25:
            days[k]["day"].append(d)
            g = others(net, "ghi_wm2", t, sid)
            if g:
                days[k]["sun"].append(st.median(g.values()))
        elif e <= -10:
            days[k]["night"].append(d)
    # sun-heating errors only show on sunny days; cloudy days just add noise
    dk = [k for k in sorted(days) if len(days[k]["day"]) >= 6 and len(days[k]["night"]) >= 6
          and days[k]["sun"] and st.mean(days[k]["sun"]) >= 400]
    flags = []
    if len(dk) >= 12:
        dd = [st.mean(days[k]["day"]) for k in dk]       # daytime difference to neighbours, per day
        nn = [st.mean(days[k]["night"]) for k in dk]     # night-time difference, per day
        splits = change_points(dd, min_seg=4, min_shift=C.TEMP_DAY_BIAS_STEP_C, t_min=4)
        if splits:
            segs = seg_means(dd, splits)
            a0, b0, base = segs[0]
            nbase = st.mean(nn[a0:b0])
            for i, (a, b, m) in enumerate(segs):
                if i == 0 or abs(m - base) < C.TEMP_DAY_BIAS_STEP_C:
                    continue
                last = i                     # run on while later segments stay off in the same direction
                while (last + 1 < len(segs) and (segs[last + 1][2] - base) * (m - base) > 0
                       and abs(segs[last + 1][2] - base) >= C.TEMP_DAY_BIAS_STEP_C):
                    last += 1
                b_end = segs[last][1]
                day_shift = st.mean(dd[a:b_end]) - base
                night_shift = st.mean(nn[a:b_end]) - nbase
                if abs(night_shift) >= 0.3 * abs(day_shift):
                    break                    # day and night moved together: weather regime, not the sensor
                k0, k1 = dk[a], dk[b_end - 1]
                rows = [t for t in diff if k0 <= solar_day(t, station.lon) <= k1]
                sense = "warm" if day_shift > 0 else "cold"
                peak_i = max(range(a, b_end), key=lambda j: dd[j] - nn[j] if sense == "warm" else nn[j] - dd[j])
                steps = ", then ".join(f"{segs[j][2] - base:+.1f} C from {dk[segs[j][0]]}" for j in range(i, last + 1))
                why = ("the sun heating the sensor (radiation shield or its surroundings), not a calibration "
                       "error" if sense == "warm" else "shading or a wet sensor in daytime")
                flags.append(Flag(sid, "temp_c", min(rows), max(rows), f"daytime readings too {sense}",
                                  "exclude", f"Against the neighbours, daytime readings run {steps} compared with "
                                  f"before (worst day {dk[peak_i]}: {dd[peak_i] - nn[peak_i]:+.1f} C day versus "
                                  f"night) while nights moved only {night_shift:+.1f} C, which points to {why}.",
                                  "tday"))
                break
    # whole-day calibration step (day and night together)
    if not flags and len(diff) > 288:
        flags += _step_flags(station, diff, iv, "temp_c", C.TEMP_OFFSET_STEP_C, "C",
                             "temperature offset step", "tstep")
    return flags


# ---------------------------------------------------------------- humidity
def check_humidity(station, series, net, iv):
    sid = station.id
    div = []
    refs = {}
    for t in sorted(series):
        x = series[t].get("rh_pct")
        o = others(net, "rh_pct", t, sid)
        if x is None or len(o) < C.MIN_NEIGHBOURS:
            continue
        m = st.median(o.values())
        refs[t] = m
        if x >= C.RH_STUCK_HIGH and m <= C.RH_NEIGHBOUR_DRY:
            div.append(t)
    flags = []
    eps = []
    for t in div:
        if eps and t - eps[-1][-1] <= timedelta(hours=3):
            eps[-1].append(t)
        else:
            eps.append([t])
    times = sorted(series)
    pos = {t: i for i, t in enumerate(times)}
    for ep in eps:
        if ep[-1] - ep[0] < timedelta(hours=3):
            continue
        i, j = pos[ep[0]], pos[ep[-1]]
        hi_ = lambda k: series[times[k]].get("rh_pct") is not None and series[times[k]]["rh_pct"] >= C.RH_STUCK_HIGH
        while i > 0 and hi_(i - 1) and times[i] - times[i - 1] == iv:
            i -= 1
        while j + 1 < len(times) and hi_(j + 1) and times[j + 1] - times[j] == iv:
            j += 1
        seg = times[i:j + 1]
        xs = [series[t]["rh_pct"] for t in seg if series[t].get("rh_pct") is not None]
        rs = [refs[t] for t in seg if t in refs]
        over = sum(1 for x in xs if x > 100)
        flags.append(Flag(sid, "rh_pct", seg[0], seg[-1], "humidity sensor stuck at saturation", "exclude",
                          f"Reads {min(xs):g}-{max(xs):g} % for {span((seg[-1] - seg[0]).total_seconds() / 60)} "
                          f"while the other stations' median fell to {min(rs):.0f} %"
                          f"{f'; {over} readings are above 100 %, which is impossible' if over else ''} - a wet "
                          f"or failed humidity sensor.", "rhstuck"))
    # slow calibration step
    days = defaultdict(list)
    for t, m in refs.items():
        days[t.date()].append(series[t]["rh_pct"] - m)
    dk = sorted(k for k in days if len(days[k]) >= 100)
    flagged = {(f.start.date(), f.end.date()) for f in flags}
    if len(dk) >= 12:
        x = [st.mean(days[k]) for k in dk]
        for k in change_points(x, min_seg=5, min_shift=C.RH_STEP_PCT, t_min=5, depth=1):
            if any(a <= dk[k] <= b for a, b in flagged):
                continue
            a, b = st.mean(x[:k]), st.mean(x[k:])
            flags.append(Flag(sid, "rh_pct", datetime.combine(dk[k], datetime.min.time()), max(series),
                              "humidity calibration shift", "exclude",
                              f"Humidity relative to the neighbours moves from {a:+.0f} to {b:+.0f} %-points "
                              f"from {dk[k]}.", "rhstep"))
    return flags


# ---------------------------------------------------------------- rain
def check_rain(station, series, net, iv):
    sid = station.id
    per_row = iv.total_seconds() / 60
    day_rows = defaultdict(list)
    for t in series:
        day_rows[t.date()].append(t)
    full = 0.9 * 1440 / per_row
    # neighbours' daily totals, only from neighbours with a complete day
    nb_tot = defaultdict(dict)
    for t, vals in net["rain_mm"].items():
        for s, x in vals.items():
            if s != sid and x is not None:
                nb_tot[t.date()][s] = nb_tot[t.date()].get(s, 0) + x
    nb_count = defaultdict(lambda: defaultdict(int))
    for t, vals in net["rain_mm"].items():
        for s, x in vals.items():
            if x is not None:
                nb_count[t.date()][s] += 1
    days = sorted(day_rows)
    info = {}
    for d in days:
        if len(day_rows[d]) < full:
            continue
        own = sum(series[t].get("rain_mm") or 0 for t in day_rows[d])
        tots = [v for s, v in nb_tot[d].items() if nb_count[d][s] >= full]
        if len(tots) < C.MIN_NEIGHBOURS:
            continue
        med = st.median(tots)
        wet_share = sum(1 for v in tots if v >= 1.0) / len(tots)
        info[d] = (own, med, wet_share, tots)
    flags = []
    # 1) silent gauge on clearly wet days
    missed = [d for d in days if d in info and info[d][0] == 0 and info[d][1] >= C.RAIN_WET_DAY_MM
              and info[d][2] >= 2 / 3]
    groups = []
    for d in missed:
        if groups:
            between = [x for x in days if groups[-1][-1] < x < d]
            if all(x in info and info[x][0] == 0 for x in between):
                groups[-1].append(d)
                continue
        groups.append([d])
    tips = sorted(t for t, v in series.items() if (v.get("rain_mm") or 0) > 0)
    blocked = []
    for g in groups:
        lost = sum(info[d][1] for d in g)
        if lost < 8:
            continue
        first_day = datetime.combine(g[0], datetime.min.time())
        last_day_end = datetime.combine(g[-1], datetime.min.time()) + timedelta(days=1)
        prev = [t for t in tips if t < first_day]
        nxt = [t for t in tips if t >= last_day_end]
        start = max(prev[-1] + iv if prev else min(series), first_day - timedelta(days=7))
        end = (nxt[0] - iv) if nxt else max(series)
        nb_sum = []
        for s in {s for d in g for s in nb_tot[d]}:
            nb_sum.append(sum(v for t, vals in net["rain_mm"].items() if start <= t <= end
                              for ss, v in vals.items() if ss == s and v is not None))
        nb_med = st.median(nb_sum) if nb_sum else lost
        # how much did the neighbours get between the last tip and the first missed day?
        lead = []
        for s in {s for d in g for s in nb_tot[d]}:
            lead.append(sum(v for t, vals in net["rain_mm"].items() if start <= t < first_day
                            for ss, v in vals.items() if ss == s and v is not None))
        lead_txt = ""
        if prev and lead and st.median(lead) < 1.0:
            lead_txt = (f" (the others had only {st.median(lead):.1f} mm between that tip and {g[0]:%d %b}, "
                        f"so the exact start of the blockage hardly matters)")
        last_tip = f"its last tip before that was at {fmt(prev[-1])}{lead_txt}" if prev else "no earlier tip"
        flags.append(Flag(sid, "rain_mm", start, end, "rain gauge blocked (records nothing)", "exclude",
                          f"Records 0 mm on {len(g)} day{'s' if len(g) > 1 else ''} when most other stations "
                          f"were wet ({', '.join(f'{d:%d %b} {info[d][1]:.0f} mm' for d in g[:4])} median) and "
                          f"nothing at all until {fmt(end + iv)}; {last_tip}.", "rainblock"))
        blocked.append((start, end, nb_med))
    # 2) bursts that the neighbours do not support
    big = [t for t, v in series.items() if (v.get("rain_mm") or 0) >= C.RAIN_BURST_MM]
    eps = []
    for t in sorted(big):
        if eps and t - eps[-1][-1] <= timedelta(hours=1):
            eps[-1].append(t)
        else:
            eps.append([t])
    burst_rows = set()
    for ep in eps:
        h0, h1 = ep[0] - timedelta(minutes=50), ep[-1] + timedelta(minutes=50)
        tot = sum(series[t]["rain_mm"] for t in ep)
        nb = defaultdict(float)
        for t, vals in net["rain_mm"].items():
            if h0 <= t <= h1:
                for s, x in vals.items():
                    if s != sid and x is not None:
                        nb[s] += x
        nbm = st.median(nb.values()) if len(nb) >= C.MIN_NEIGHBOURS else None
        if nbm is None or nbm >= 1.0:
            continue
        ctx = ""
        for bs, be, nbsum in blocked:
            if timedelta(0) <= ep[0] - be <= timedelta(hours=2):
                ctx = (f"; it comes straight after the silent spell and is close to the {nbsum:.0f} mm the other "
                       f"stations measured meanwhile - water released when the blocked funnel was cleared")
        flags.append(Flag(sid, "rain_mm", ep[0], ep[-1], "rain burst not seen anywhere else", "exclude",
                          f"{tot:.1f} mm in {span(len(ep) * per_row)} while the other stations had "
                          f"{nbm:.1f} mm (median) around then{ctx}.", "rainburst"))
        burst_rows.update(ep)
    # 3) local showers (keep) and 4) snow in an unheated bucket (keep)
    for d, (own, med, share, tots) in info.items():
        own -= sum(series[t]["rain_mm"] for t in day_rows[d] if t in burst_rows)
        if own >= C.RAIN_LOCAL_MM and med < 1.0:
            rh = [series[t].get("rh_pct") for t in day_rows[d] if series[t].get("rh_pct") is not None]
            if rh and max(rh) >= 85:
                ts = [t for t in day_rows[d] if (series[t].get("rain_mm") or 0) > 0 and t not in burst_rows]
                flags.append(Flag(sid, "rain_mm", ts[0], ts[-1], "rain at this station only", "keep",
                                  f"{own:.1f} mm here while the other stations' median was {med:.1f} mm, but the "
                                  f"station's own humidity reached {max(rh):.0f} % - a local shower.", "rainlocal"))
    snow_days = []
    for d in days:
        rows = [t for t in day_rows[d] if (series[t].get("rain_mm") or 0) > 0 and
                series[t].get("temp_c") is not None and series[t]["temp_c"] <= C.SNOW_TEMP_C]
        amt = sum(series[t]["rain_mm"] for t in rows)
        if amt >= C.SNOW_DAY_MM:
            snow_days.append((d, rows, amt))
    grp = []
    for d, rows, amt in snow_days:
        if grp and (d - grp[-1][-1][0]).days <= 1:
            grp[-1].append((d, rows, amt))
        else:
            grp.append([(d, rows, amt)])
    for g in grp:
        rows = [t for _, r, _ in g for t in r]
        amt = sum(a for _, _, a in g)
        tmin = min(series[t]["temp_c"] for t in rows)
        flags.append(Flag(sid, "rain_mm", min(rows), max(rows), "precipitation in sub-zero air (snow)", "keep",
                          f"{amt:.1f} mm recorded while the air was {C.SNOW_TEMP_C:g} C or colder (down to "
                          f"{tmin:.1f} C): this fell as snow, so the total is plausible but an unheated tipping "
                          f"bucket would record it late, when it melts.", "snow"))
    return flags


# ---------------------------------------------------------------- sunlight
def check_ghi(station, series, net, iv):
    sid = station.id
    if station.lat is None:
        return []
    from .solar import clear_sky_max
    flags = []
    over, dark = [], []
    for t in sorted(series):
        g = series[t].get("ghi_wm2")
        if g is None:
            continue
        mid = t - iv / 2
        if g > clear_sky_max(mid, station.lat, station.lon):
            over.append(t)
        e = elevation_deg(mid, station.lat, station.lon)
        o = others(net, "ghi_wm2", t, sid)
        if e > 15 and len(o) >= C.MIN_NEIGHBOURS:
            m = st.median(o.values())
            if m > 300 and g < 0.1 * m:
                dark.append(t)
    for lst, issue, why, kind in ((over, "sunlight above what the sun can deliver",
                                   "more than the clear-sky maximum for that sun height", "ghiover"),
                                  (dark, "sunlight sensor dark in daylight",
                                   "under a tenth of the neighbours in bright daylight - covered (snow, dirt) "
                                   "or failed", "ghidark")):
        eps = []
        for t in lst:
            if eps and t - eps[-1][-1] <= timedelta(hours=1):
                eps[-1].append(t)
            else:
                eps.append([t])
        for ep in eps:
            if kind == "ghidark" and len(ep) < 6:
                continue
            vals = [series[t]["ghi_wm2"] for t in ep]
            flags.append(Flag(sid, "ghi_wm2", ep[0], ep[-1], issue, "exclude",
                              f"{len(ep)} reading{'s' if len(ep) > 1 else ''} ({min(vals):g}-{max(vals):g} W/m2) "
                              f"{why}.", kind))
    # step in the daily ratio (soiling, tilt, a new sensor)
    days = defaultdict(lambda: [0.0, 0.0])
    for t, v in series.items():
        o = others(net, "ghi_wm2", t, sid)
        if v.get("ghi_wm2") is None or len(o) < C.MIN_NEIGHBOURS:
            continue
        k = solar_day(t, station.lon)
        days[k][0] += v["ghi_wm2"]
        days[k][1] += st.median(o.values())
    dk = [k for k in sorted(days) if days[k][1] > 1000]
    if len(dk) >= 12:
        x = [math.log(max(days[k][0], 1) / days[k][1]) for k in dk]
        for k in change_points(x, min_seg=4, min_shift=math.log(C.GHI_RATIO_STEP), t_min=5, depth=1):
            a, b = math.exp(st.mean(x[:k])), math.exp(st.mean(x[k:]))
            flags.append(Flag(sid, "ghi_wm2", datetime.combine(dk[k], datetime.min.time()), max(series),
                              "sunlight sensor sensitivity changed", "exclude",
                              f"Daily sunlight relative to the neighbours moves from {a:.2f}x to {b:.2f}x from "
                              f"{dk[k]}.", "ghistep"))
    return flags


# ---------------------------------------------------------------- "keep": a high station is different
def elevation_keeps(station, series, net, stations):
    """Stations far above the rest are colder, windier and sunnier. Say so, so nobody 'fixes' it."""
    elevs = [s.elev for s in stations.values() if s.elev is not None and s.id != station.id]
    if station.elev is None or len(elevs) < C.MIN_NEIGHBOURS:
        return []
    dh = station.elev - st.median(elevs)
    if dh < C.HIGH_STATION_M:
        return []
    sid = station.id
    t0, t1 = min(series), max(series)
    acc = defaultdict(lambda: [0.0, 0.0, 0])
    for t, v in series.items():
        for ch in ("temp_c", "wind_kmh", "ghi_wm2"):
            o = others(net, ch, t, sid)
            if v.get(ch) is None or len(o) < C.MIN_NEIGHBOURS:
                continue
            a = acc[ch]
            a[0] += v[ch]
            a[1] += st.median(o.values())
            a[2] += 1
    flags = []
    if acc["temp_c"][2]:
        d = (acc["temp_c"][0] - acc["temp_c"][1]) / acc["temp_c"][2]
        exp = -C.LAPSE_C_PER_M * dh
        if d <= -3 and abs(d - exp) <= 3:
            flags.append(Flag(sid, "temp_c", t0, t1, "much colder than the network", "keep",
                              f"Averages {d:.1f} C against the other stations, close to the {exp:.1f} C expected "
                              f"for being {dh:.0f} m higher - real.", "elevkeep"))
    if acc["wind_kmh"][2] and acc["wind_kmh"][1] > 0:
        r = acc["wind_kmh"][0] / acc["wind_kmh"][1]
        if r >= 1.3:
            flags.append(Flag(sid, "wind_kmh", t0, t1, "much windier than the network", "keep",
                              f"Wind averages {r:.1f}x the other stations' median; an exposed site {dh:.0f} m above "
                              f"the rest - real.", "elevkeep"))
    if acc["ghi_wm2"][2] and acc["ghi_wm2"][1] > 0:
        r = acc["ghi_wm2"][0] / acc["ghi_wm2"][1]
        if r >= 1.05:
            flags.append(Flag(sid, "ghi_wm2", t0, t1, "sunnier than the network", "keep",
                              f"Sunlight totals {r:.2f}x the other stations' median; thinner air at "
                              f"{station.elev:.0f} m lets more through - real.", "elevkeep"))
    return flags
