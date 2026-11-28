"""Checks that need only the station itself (plus a glance at the neighbours to
confirm a flat line is not simply calm weather)."""
import statistics as st
from collections import defaultdict
from datetime import timedelta

from . import config as C
from .flags import Flag, span
from .io import CHANNELS
from .solar import elevation_deg

CODE_WHY = {
    85.0: "85.0 C is the power-on value of a common digital temperature sensor, written when a reading fails",
    -40.0: "-40.0 C is the bottom of the sensor range, written when a reading fails",
    -127.0: "-127 C is what digital sensors report when disconnected",
}


def _episodes(times, max_gap):
    """Group sorted times into runs where consecutive times are at most max_gap apart."""
    out = []
    for t in times:
        if out and t - out[-1][-1] <= max_gap:
            out[-1].append(t)
        else:
            out.append([t])
    return out


def _neighbour_median(net, ch, t, sid):
    vals = [x for s, x in net[ch].get(t, {}).items() if s != sid and x is not None]
    return st.median(vals) if len(vals) >= C.MIN_NEIGHBOURS else None


def single_station(station, series, net):
    sid, iv = station.id, timedelta(minutes=station.interval)
    times = sorted(series)
    flags, mask = [], defaultdict(set)
    for ch in CHANNELS:
        vals = [(t, series[t].get(ch)) for t in times]
        lo, hi = C.RANGES[ch]
        codes = C.ERROR_CODES.get(ch, set()) | C.ERROR_CODES["*"]
        bad = {}
        for t, x in vals:
            if x is None:
                continue
            if x in codes:
                bad[t] = ("code", x)
            elif x < lo or x > hi:
                bad[t] = ("range", x)
        for ep in _episodes(sorted(bad), timedelta(hours=1)):
            xs = [bad[t][1] for t in ep]
            kinds = {bad[t][0] for t in ep}
            if kinds == {"code"} and len(set(xs)) == 1 and xs[0] in CODE_WHY:
                why, issue = CODE_WHY[xs[0]], "sensor error value"
            elif ch == "rh_pct":
                why, issue = "humidity cannot exceed 100 %", "impossible value"
            else:
                why, issue = f"outside the possible range {lo:g} to {hi:g}", "impossible value"
            shown = ", ".join(f"{x:g}" for x in sorted(set(xs))[:4])
            n = len(ep)
            flags.append(Flag(sid, ch, ep[0], ep[-1], issue, "exclude",
                              f"{n} reading{'s' if n > 1 else ''} of {shown}; {why}.", "range"))
            mask[ch].update(ep)
        # one-reading spikes that come straight back
        if ch in C.SPIKE_JUMP:
            J = C.SPIKE_JUMP[ch]
            for i in range(1, len(vals) - 1):
                (t0, a), (t1, x), (t2, b) = vals[i - 1], vals[i], vals[i + 1]
                if None in (a, x, b) or t1 in bad or t1 - t0 != iv or t2 - t1 != iv:
                    continue
                if abs(x - a) > J and abs(x - b) > J and abs(a - b) < J / 2:
                    flags.append(Flag(sid, ch, t1, t1, "spike", "exclude",
                                      f"One reading of {x:g} between {a:g} and {b:g}; a jump that large "
                                      f"and straight back is not weather.", "spike"))
                    mask[ch].add(t1)
        # flat lines
        if ch in C.STUCK_HOURS:
            need = int(C.STUCK_HOURS[ch] * 60 / station.interval)
            i = 0
            while i < len(vals):
                j = i
                while (j + 1 < len(vals) and vals[j + 1][1] is not None and vals[j + 1][1] == vals[i][1]
                       and vals[j + 1][0] - vals[j][0] == iv):
                    j += 1
                run = vals[i:j + 1]
                x = vals[i][1]
                i = j + 1
                if x is None or len(run) < need:
                    continue
                rt = [t for t, _ in run]
                if any(t in bad for t in rt):
                    continue
                if ch == "rh_pct" and x >= C.RH_STUCK_HIGH:
                    continue                       # saturated air: judged against neighbours later
                if ch == "ghi_wm2" and x == 0:
                    lit = [t for t in rt if station.lat is not None and
                           elevation_deg(t - iv / 2, station.lat, station.lon) > 10]
                    if len(lit) < need * 2:
                        continue                   # night
                    rt = lit
                if ch == "wind_dir_deg":
                    ws = [series[t].get("wind_kmh") for t in rt]
                    if sum(1 for w in ws if w is not None and w > 3) < len(rt) * 0.8:
                        continue                   # vane can rest in calm air
                ref = [m for m in (_neighbour_median(net, ch, t, sid) for t in rt) if m is not None]
                if len(ref) < len(rt) * 0.5:
                    continue
                rng = max(ref) - min(ref)
                if ch == "wind_kmh" and x == 0 and st.median(ref) < 10:
                    continue                       # calm everywhere
                if rng < C.STUCK_NEIGHBOUR_RANGE[ch]:
                    continue
                mins = len(rt) * station.interval
                issue = "sunlight sensor dark in daylight" if ch == "ghi_wm2" and x == 0 else "stuck sensor (flat line)"
                flags.append(Flag(sid, ch, rt[0], rt[-1], issue, "exclude",
                                  f"Reads exactly {x:g} for {span(mins)} ({len(rt)} readings) while the other "
                                  f"stations' median moved between {min(ref):.1f} and {max(ref):.1f}.", "stuck"))
                mask[ch].update(rt)
    return flags, mask
