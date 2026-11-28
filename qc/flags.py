"""The Flag record, tidying overlapping flags, and writing flags.csv."""
import csv
from dataclasses import dataclass
from datetime import datetime, timedelta

COLUMNS = ["station_id", "channel", "start_utc", "end_utc", "issue", "action", "note"]


@dataclass
class Flag:
    station_id: str
    channel: str          # a data column, "all" or "metadata"
    start: datetime
    end: datetime
    issue: str
    action: str           # exclude | correct | keep
    note: str
    kind: str = ""        # internal: which check raised it (used for merging)


def fmt(t: datetime) -> str:
    return t.strftime("%Y-%m-%d %H:%M")


def span(minutes: float) -> str:
    """Human duration: '35.8 h', '3 days', '40 min'."""
    if minutes < 90:
        return f"{minutes:.0f} min"
    h = minutes / 60
    if h < 48:
        return f"{h:.1f} h".replace(".0 h", " h")
    return f"{h / 24:.1f} days".replace(".0 days", " days")


def consolidate(flags, merge_gap=timedelta(hours=2)):
    """Merge touching flags raised by the same check, then drop exclude flags that
    sit entirely inside a bigger exclude flag for the same station and channel."""
    flags = sorted(flags, key=lambda f: (f.station_id, f.channel, f.kind, f.action, f.start))
    merged = []
    for f in flags:
        last = merged[-1] if merged else None
        if (last and last.kind == f.kind and last.kind and last.station_id == f.station_id
                and last.channel == f.channel and last.action == f.action
                and f.start - last.end <= merge_gap):
            last.end = max(last.end, f.end)
            last._count = getattr(last, "_count", 1) + 1
        else:
            merged.append(f)
    for f in merged:                        # say how many separate events a merged row holds
        n = getattr(f, "_count", 1)
        if n > 1 and "{n}" in f.note:
            f.note = f.note.replace("{n}", str(n))
        f.note = f.note.replace("{n}", "1")
    out = []
    for f in merged:
        inside = any(g is not f and g.action == "exclude" and f.action == "exclude"
                     and g.station_id == f.station_id and g.channel == f.channel
                     and g.start <= f.start and f.end <= g.end
                     and (g.end - g.start) > (f.end - f.start)
                     for g in merged)
        if not inside:
            out.append(f)
    return sorted(out, key=lambda f: (f.station_id, f.start, f.channel))


def write_csv(flags, path):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(COLUMNS)
        for f in flags:
            w.writerow([f.station_id, f.channel, fmt(f.start), fmt(f.end), f.issue, f.action, f.note])
