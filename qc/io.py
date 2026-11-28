"""Reading the data pack (stations.csv, data/*.csv, gps/*.nmea)."""
import csv
import math
import os
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

CHANNELS = ["temp_c", "rh_pct", "pressure_hpa", "wind_kmh", "wind_dir_deg", "rain_mm", "ghi_wm2"]
_TS_FORMATS = ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M",
               "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%SZ", "%Y/%m/%d %H:%M")


def parse_ts(s: str) -> Optional[datetime]:
    s = (s or "").strip()
    for f in _TS_FORMATS:
        try:
            return datetime.strptime(s, f)
        except ValueError:
            pass
    return None


def to_float(s) -> Optional[float]:
    if s is None:
        return None
    s = str(s).strip()
    if s == "" or s.lower() in ("na", "nan", "null", "none", "-", "n/a"):
        return None
    try:
        x = float(s)
    except ValueError:
        return None
    if math.isnan(x) or math.isinf(x):
        return None
    return x


@dataclass
class Station:
    id: str
    name: str
    lat: Optional[float]
    lon: Optional[float]
    elev: Optional[float]
    interval: int  # minutes


@dataclass
class Row:
    idx: int            # position among the data rows of the file
    ts: datetime        # logger timestamp exactly as written
    v: dict             # channel -> float or None


@dataclass
class GpsFix:
    idx: int
    logger_ts: datetime
    kind: str                 # "RMC" or "GGA"
    checksum_ok: bool
    gps_dt: Optional[datetime]  # RMC only: the satellite date-time
    valid: bool               # RMC status A / GGA fix quality > 0
    lat: Optional[float]
    lon: Optional[float]
    alt: Optional[float]      # GGA only: metres above mean sea level


def _open(path):
    return open(path, newline="", encoding="utf-8-sig", errors="replace")


def load_stations(pack: str) -> dict:
    path = os.path.join(pack, "stations.csv")
    out = {}
    if not os.path.exists(path):
        return out
    with _open(path) as f:
        for row in csv.DictReader(f):
            row = {(k or "").strip(): (v or "").strip() for k, v in row.items() if k}
            sid = row.get("station_id")
            if not sid:
                continue
            iv = to_float(row.get("logger_interval_min"))
            out[sid] = Station(sid, row.get("name", ""), to_float(row.get("lat")),
                               to_float(row.get("lon")), to_float(row.get("elevation_m")),
                               int(iv) if iv and iv > 0 else 10)
    return out


def station_ids(pack: str, stations: dict) -> list:
    ids = set(stations)
    ddir = os.path.join(pack, "data")
    if os.path.isdir(ddir):
        for fn in os.listdir(ddir):
            if fn.lower().endswith(".csv"):
                ids.add(fn[:-4])
    return sorted(ids)


def read_data(pack: str, sid: str):
    """Return (rows, unreadable_line_count) or (None, 0) when the file is missing."""
    path = os.path.join(pack, "data", f"{sid}.csv")
    if not os.path.exists(path):
        return None, 0
    rows, bad, header = [], 0, None
    with _open(path) as f:
        for line in csv.reader(f):
            if not line or all(not c.strip() for c in line):
                continue
            if header is None:
                header = [c.strip() for c in line]
                continue
            rec = dict(zip(header, line))
            ts = parse_ts(rec.get("timestamp_utc", ""))
            if ts is None:
                bad += 1
                continue
            rows.append(Row(len(rows), ts, {c: to_float(rec.get(c)) for c in CHANNELS}))
    return rows, bad


def _checksum_ok(sentence: str) -> bool:
    if not sentence.startswith("$") or "*" not in sentence:
        return False
    body, ck = sentence[1:].split("*", 1)
    c = 0
    for ch in body:
        c ^= ord(ch)
    try:
        return c == int(ck.strip()[:2], 16)
    except ValueError:
        return False


def _dm(v: str, hemi: str) -> Optional[float]:
    x = to_float(v)
    if x is None:
        return None
    d = int(x / 100)
    val = d + (x - d * 100) / 60
    return -val if hemi in ("S", "W") else val


def read_gps(pack: str, sid: str):
    """Parse 'logger timestamp,NMEA sentence' lines. Returns a list of GpsFix (maybe empty)."""
    path = os.path.join(pack, "gps", f"{sid}.nmea")
    out = []
    if not os.path.exists(path):
        return out
    seen = set()
    with _open(path) as f:
        for line in f:
            line = line.strip()
            if not line or "," not in line:
                continue
            if line in seen:            # an exact repeat of a line is a re-send, not new information
                continue
            seen.add(line)
            lts, sentence = line.split(",", 1)
            lt = parse_ts(lts)
            if lt is None:
                continue
            ok = _checksum_ok(sentence)
            f_ = sentence.split("*")[0].split(",")
            kind = f_[0][-3:] if f_ else ""
            try:
                if kind == "RMC" and len(f_) >= 10:
                    gdt = None
                    if f_[1] and f_[9]:
                        try:
                            gdt = datetime.strptime(f_[9] + f_[1].split(".")[0].zfill(6), "%d%m%y%H%M%S")
                        except ValueError:
                            gdt = None
                    out.append(GpsFix(len(out), lt, "RMC", ok, gdt, f_[2] == "A",
                                      _dm(f_[3], f_[4]), _dm(f_[5], f_[6]), None))
                elif kind == "GGA" and len(f_) >= 10:
                    q = to_float(f_[6]) or 0
                    out.append(GpsFix(len(out), lt, "GGA", ok, None, q > 0,
                                      _dm(f_[2], f_[3]), _dm(f_[4], f_[5]), to_float(f_[9])))
            except (IndexError, ValueError):
                continue
    return out
