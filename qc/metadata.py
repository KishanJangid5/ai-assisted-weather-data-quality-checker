"""Station metadata against what the station itself reports (GPS position and
altitude, pressure level), plus the health of the GPS link."""
import math
import statistics as st

from . import config as C
from .flags import Flag


def haversine_m(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(a))


def _decimals(x: float) -> int:
    s = repr(float(x))
    return len(s.split(".")[1]) if "." in s else 0


def _swapped(sheet: float, gps: float) -> bool:
    d = max(1, _decimals(sheet))
    a, b = f"{sheet:.{d}f}", f"{gps:.{d}f}"
    return a != b and sorted(a) == sorted(b)


def standard_pressure(elev_m: float) -> float:
    return 1013.25 * (1 - 2.25577e-5 * elev_m) ** 5.25588


def gps_position(fixes):
    pos = [(f.lat, f.lon) for f in fixes if f.checksum_ok and f.valid and f.lat is not None and f.lon is not None]
    if not pos:
        return None
    return st.median(p[0] for p in pos), st.median(p[1] for p in pos), len(pos)


def check_metadata(station, fixes, series):
    flags = []
    if not series:
        return flags
    t0, t1 = min(series), max(series)
    sid = station.id
    gp = gps_position(fixes)
    if gp:
        mlat, mlon, n = gp
        if station.lat is None or station.lon is None:
            flags.append(Flag(sid, "metadata", t0, t1, "coordinates missing", "correct",
                              f"stations.csv has no position; {n} GPS fixes give {mlat:.4f}, {mlon:.4f}.", "pos"))
        else:
            d = haversine_m(mlat, mlon, station.lat, station.lon)
            if d > C.POSITION_TOL_M:
                parts = []
                if abs(mlat - station.lat) * 111_000 > C.POSITION_TOL_M:
                    sw = " (two digits look swapped)" if _swapped(station.lat, mlat) else ""
                    parts.append(f"latitude {station.lat} should be {mlat:.4f}{sw}")
                if abs(mlon - station.lon) * 111_000 * math.cos(math.radians(mlat)) > C.POSITION_TOL_M:
                    sw = " (two digits look swapped)" if _swapped(station.lon, mlon) else ""
                    parts.append(f"longitude {station.lon} should be {mlon:.4f}{sw}")
                flags.append(Flag(sid, "metadata", t0, t1, "wrong position in stations.csv", "correct",
                                  f"All {n} GPS fixes put the station {d / 1000:.1f} km from the install-sheet "
                                  f"position; {', '.join(parts) or 'use the GPS position'}.", "pos"))
    alts = [f.alt for f in fixes if f.kind == "GGA" and f.checksum_ok and f.valid and f.alt is not None]
    if alts and station.elev is not None:
        ma = st.median(alts)
        if abs(ma - station.elev) > C.ALTITUDE_TOL_M:
            flags.append(Flag(sid, "metadata", t0, t1, "elevation in stations.csv disagrees with GPS", "correct",
                              f"GPS altitude is {ma:.0f} m (median of {len(alts)} fixes) but stations.csv says "
                              f"{station.elev:.0f} m; elevation matters for comparing pressure.", "elev"))
    pres = [v["pressure_hpa"] for v in series.values() if v.get("pressure_hpa") is not None]
    if pres and station.elev is not None:
        exp, med = standard_pressure(station.elev), st.median(pres)
        if abs(med - exp) > C.PRESSURE_ELEV_TOL_HPA:
            flags.append(Flag(sid, "metadata", t0, t1, "pressure level does not fit the elevation", "keep",
                              f"Median station pressure {med:.0f} hPa, but {station.elev:.0f} m implies about "
                              f"{exp:.0f} hPa; either the elevation or the pressure units are wrong.", "pelev"))
    total = len(fixes)
    bad = sum(1 for f in fixes if not f.checksum_ok)
    if total >= 50 and bad / total > C.GPS_BAD_CHECKSUM_FRAC:
        flags.append(Flag(sid, "metadata", t0, t1, "noisy GPS serial link", "keep",
                          f"{bad} of {total} GPS sentences fail their checksum ({100 * bad / total:.1f} %, well above "
                          f"the rest of the network); they were ignored and the clock and position are unaffected, "
                          f"but the GPS cable or connector is worth a look.", "gpsck"))
    return flags
