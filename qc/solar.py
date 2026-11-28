"""Sun position (NOAA approximation, good to about a minute) - used to check clocks
and to separate day from night."""
import math
from datetime import datetime, date, timedelta


def _gamma(t: datetime) -> float:
    doy = t.timetuple().tm_yday
    hr = t.hour + t.minute / 60 + t.second / 3600
    return 2 * math.pi / 365 * (doy - 1 + (hr - 12) / 24)


def equation_of_time_min(t: datetime) -> float:
    g = _gamma(t)
    return 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g)
                     - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))


def declination_rad(t: datetime) -> float:
    g = _gamma(t)
    return (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g)
            - 0.006758 * math.cos(2 * g) + 0.000907 * math.sin(2 * g)
            - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))


def elevation_deg(t: datetime, lat: float, lon: float) -> float:
    """Solar elevation in degrees at UTC time t (lon east-positive)."""
    eqt = equation_of_time_min(t)
    tst = t.hour * 60 + t.minute + t.second / 60 + eqt + 4 * lon
    ha = math.radians(tst / 4 - 180)
    la = math.radians(lat)
    d = declination_rad(t)
    cz = math.sin(la) * math.sin(d) + math.cos(la) * math.cos(d) * math.cos(ha)
    return math.degrees(math.asin(max(-1.0, min(1.0, cz))))


def solar_noon_minutes(day: date, lon: float) -> float:
    """Minutes after 00:00 UTC when the sun is highest."""
    t = datetime(day.year, day.month, day.day, 12) - timedelta(hours=lon / 15)
    return 720 - 4 * lon - equation_of_time_min(t)


def clear_sky_max(t: datetime, lat: float, lon: float) -> float:
    """A generous upper bound for global horizontal irradiance (W/m2)."""
    e = elevation_deg(t, lat, lon)
    if e <= 0:
        return 60.0      # twilight/diffuse allowance
    return 1361 * 1.1 * math.sin(math.radians(e)) + 120
