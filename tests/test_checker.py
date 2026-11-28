"""Two tests, no extra libraries:

1. On the real pack, the checker finds the known problems and nothing else.
2. On a copy with twelve NEW faults planted where the data was clean, it finds all
   of them (and still finds the original ones) - the best stand-in we have for
   "it must work on a pack it has not seen".

    python tests/test_checker.py <pack_folder>
"""
import os
import sys
import tempfile
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import check  # noqa: E402
from inject_faults import inject  # noqa: E402

P = lambda s: datetime.strptime(s, "%Y-%m-%d %H:%M")

# what a careful person finds in the original pack (station, channel, start, words in issue)
KNOWN = [
    ("S02", "pressure_hpa", P("2025-03-21 17:20"), "pressure"),
    ("S03", "temp_c", P("2025-03-18 06:00"), "stuck"),
    ("S03", "temp_c", P("2025-03-05 14:20"), "error"),
    ("S04", "rain_mm", P("2025-03-29 00:00"), "blocked"),
    ("S04", "rain_mm", P("2025-04-02 16:10"), "burst"),
    ("S04", "temp_c", P("2025-03-20 00:00"), "daytime"),
    ("S05", "rh_pct", P("2025-03-08 00:00"), "humidity"),
    ("S05", "metadata", None, "position"),
    ("S06", "all", P("2025-03-24 16:10"), "clock"),
    ("S07", "wind_kmh", P("2025-03-26 16:00"), "wind"),
    ("S08", "all", P("2025-03-16 14:00"), "no data"),
    ("S08", "all", P("2025-04-05 00:00"), "duplicate"),
]


def found(flags, sid, ch, t, word, slack=timedelta(hours=8)):
    # 8 h: day-based checks start their flag at local solar midnight (about 07:00 UTC here)
    for f in flags:
        if f.station_id != sid or f.channel != ch or word not in f.issue.lower():
            continue
        if t is None or (f.start - slack <= t <= f.end + slack):
            return f
    return None


def report(title, expected, flags):
    print(f"\n{title}")
    ok = 0
    for sid, ch, t, word in expected:
        f = found(flags, sid, ch, t, word)
        ok += bool(f)
        when = t.strftime("%m-%d %H:%M") if t else "-"
        print(f"  {'PASS' if f else 'MISS'}  {sid} {ch:13s} {when:12s} {word:10s}"
              + (f"-> {f.issue} [{f.action}]" if f else ""))
    return ok


def main(pack):
    out = os.path.join(tempfile.gettempdir(), "flags_test.csv")
    flags = check.run(pack, out, quiet=True)
    ok1 = report("Original pack: known problems", KNOWN, flags)
    expected_exclude_correct = {(s, c, w) for s, c, _, w in KNOWN}
    extra = [f for f in flags if f.action != "keep" and not any(
        f.station_id == s and f.channel == c and w in f.issue.lower() for s, c, w in expected_exclude_correct)]
    print(f"  unexpected exclude/correct flags: {len(extra)}")
    for f in extra:
        print(f"    ? {f.station_id} {f.channel} {f.start} {f.issue}")

    with tempfile.TemporaryDirectory() as tmp:
        dst = os.path.join(tmp, "pack_with_new_faults")
        planted = inject(pack, dst)
        flags2 = check.run(dst, os.path.join(tmp, "flags.csv"), quiet=True)
        ok2 = report(f"Pack with {len(planted)} planted faults", planted, flags2)
        ok3 = report("...and the original problems are still found", KNOWN, flags2)
    total = len(KNOWN) + len(planted) + len(KNOWN)
    passed = ok1 + ok2 + ok3
    print(f"\n{passed}/{total} expected flags found; {len(extra)} unexpected on the original pack.")
    return 0 if passed == total and not extra else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
