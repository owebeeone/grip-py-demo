"""Small, dependency-free sky model for the Night Sky Planner.

Positions use low-precision formulas (a fraction of a degree for the Sun and
the stars, about a degree for the Moon and the planets). That is plenty for
planning which target to image when, and keeps the demo self-contained.

Dates are naive datetimes, as the AppKit date picker reports them. They are
read as wall-clock time *at the chosen site* (each site carries its civil time
zone), so "23:00" means late evening wherever the telescope is, and the results
do not depend on the time zone of the computer running the planner. Aware
datetimes are taken as the instant they name.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from math import acos, asin, atan2, cos, degrees, radians, sin, sqrt, tan
from zoneinfo import ZoneInfo

J2000 = 2451545.0
SYNODIC_MONTH = 29.530588853


@dataclass(frozen=True)
class Site:
    name: str
    latitude: float
    longitude: float
    zone: str = 'UTC'

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.zone)


SITES = (
    Site('Siding Spring', -31.27, 149.07, 'Australia/Sydney'),
    Site('Sydney', -33.87, 151.21, 'Australia/Sydney'),
    Site('Atacama', -24.63, -70.40, 'America/Santiago'),
    Site('Mauna Kea', 19.82, -155.47, 'Pacific/Honolulu'),
    Site('La Palma', 28.76, -17.89, 'Atlantic/Canary'),
    Site('Greenwich', 51.48, 0.0, 'Europe/London'),
)
SITE_NAMES = tuple(site.name for site in SITES)


def site_named(name: str) -> Site:
    for site in SITES:
        if site.name == name:
            return site
    return SITES[0]


@dataclass(frozen=True)
class Target:
    name: str
    title: str
    ra_hours: float | None = None   # J2000 right ascension; None for solar-system bodies
    dec: float | None = None
    body: str | None = None


CATALOG = (
    Target('M31', 'Andromeda Galaxy', 0.712, 41.27),
    Target('M42', 'Orion Nebula', 5.588, -5.39),
    Target('M45', 'Pleiades', 3.790, 24.12),
    Target('M8', 'Lagoon Nebula', 18.060, -24.38),
    Target('M13', 'Hercules Cluster', 16.695, 36.46),
    Target('M51', 'Whirlpool Galaxy', 13.498, 47.20),
    Target('M57', 'Ring Nebula', 18.893, 33.03),
    Target('M104', 'Sombrero Galaxy', 12.666, -11.62),
    Target('NGC 104', '47 Tucanae', 0.401, -72.08),
    Target('NGC 3372', 'Carina Nebula', 10.750, -59.87),
    Target('NGC 5139', 'Omega Centauri', 13.446, -47.48),
    Target('NGC 7000', 'North America Nebula', 20.980, 44.33),
    Target('LMC', 'Large Magellanic Cloud', 5.392, -69.76),
    Target('Sirius', 'Brightest star', 6.752, -16.72),
    Target('Betelgeuse', 'Red supergiant', 5.919, 7.41),
    Target('Moon', 'Earth\'s Moon', body='moon'),
    Target('Mars', 'The red planet', body='mars'),
    Target('Jupiter', 'Gas giant', body='jupiter'),
    Target('Saturn', 'Ringed planet', body='saturn'),
)
_BY_KEY = {target.name.lower(): target for target in CATALOG}
_BY_KEY.update({target.title.lower(): target for target in CATALOG})


def find_target(name: str) -> Target | None:
    return _BY_KEY.get(name.strip().lower())


def catalog_hint(limit: int = 8) -> str:
    return ', '.join(target.name for target in CATALOG[:limit])


# -- time ---------------------------------------------------------------------

def site_instant(moment: datetime, site: Site) -> datetime:
    """The aware instant of ``moment``; a naive moment is wall time at ``site``."""
    if moment.tzinfo is None:
        return moment.replace(tzinfo=site.tz)
    return moment


def julian_day(moment: datetime, site: Site) -> float:
    """Julian day of ``moment`` read at ``site`` (see the module docstring)."""
    return site_instant(moment, site).astimezone(timezone.utc).timestamp() / 86400.0 + 2440587.5


def zone_label(moment: datetime, site: Site) -> str:
    """Short time-zone name for labelling times shown at ``site`` (e.g. AEDT)."""
    return site_instant(moment, site).tzname() or site.zone


def night_anchor(moment: datetime) -> datetime:
    """Site-local noon that starts the night containing the site wall time ``moment``.

    Astronomical darkness never reaches local noon (civil noon is within a couple
    of hours of solar noon), so the 24 hours after the anchor hold one night and
    its dark span is contiguous.
    """
    day = moment.date() if moment.hour >= 12 else moment.date() - timedelta(days=1)
    return datetime(day.year, day.month, day.day, 12, 0)


# -- positions ------------------------------------------------------------------

def _obliquity(n: float) -> float:
    return radians(23.439 - 0.0000004 * n)


def _ecliptic_to_equatorial(lon: float, lat: float, eps: float) -> tuple[float, float]:
    ra = atan2(sin(lon) * cos(eps) - tan(lat) * sin(eps), cos(lon))
    dec = asin(sin(lat) * cos(eps) + cos(lat) * sin(eps) * sin(lon))
    return degrees(ra) % 360.0, degrees(dec)


def sun_radec(jd: float) -> tuple[float, float]:
    n = jd - J2000
    mean = 280.460 + 0.9856474 * n
    g = radians(357.528 + 0.9856003 * n)
    lon = radians(mean + 1.915 * sin(g) + 0.020 * sin(2 * g))
    return _ecliptic_to_equatorial(lon, 0.0, _obliquity(n))


def _moon_ecliptic(jd: float) -> tuple[float, float]:
    d = jd - J2000
    mean = 218.316 + 13.176396 * d
    anomaly = radians(134.963 + 13.064993 * d)
    node = radians(93.272 + 13.229350 * d)
    return radians(mean + 6.289 * sin(anomaly)), radians(5.128 * sin(node))


def moon_radec(jd: float) -> tuple[float, float]:
    lon, lat = _moon_ecliptic(jd)
    return _ecliptic_to_equatorial(lon, lat, _obliquity(jd - J2000))


_PLANETS = {
    # N, i, w, a, e, M with their daily rates (Schlyter's mean elements).
    'mars': ((49.5574, 2.11081e-5), (1.8497, -1.78e-8), (286.5016, 2.92961e-5), 1.523688,
             (0.093405, 2.516e-9), (18.6021, 0.5240207766)),
    'jupiter': ((100.4542, 2.76854e-5), (1.3030, -1.557e-7), (273.8777, 1.64505e-5), 5.20256,
                (0.048498, 4.469e-9), (19.8950, 0.0830853001)),
    'saturn': ((113.6634, 2.38980e-5), (2.4886, -1.081e-7), (339.3939, 2.97661e-5), 9.55475,
               (0.055546, -9.499e-9), (316.9670, 0.0334442282)),
}


def _kepler(mean: float, e: float) -> float:
    big_e = mean + e * sin(mean) * (1.0 + e * cos(mean))
    for _ in range(6):
        big_e -= (big_e - e * sin(big_e) - mean) / (1.0 - e * cos(big_e))
    return big_e


def _orbit_xy(a: float, e: float, mean: float) -> tuple[float, float]:
    big_e = _kepler(mean, e)
    xv = a * (cos(big_e) - e)
    yv = a * sqrt(1.0 - e * e) * sin(big_e)
    return atan2(yv, xv), sqrt(xv * xv + yv * yv)


def planet_radec(body: str, jd: float) -> tuple[float, float]:
    d = jd - 2451543.5
    (n0, n1), (i0, i1), (w0, w1), a, (e0, e1), (m0, m1) = _PLANETS[body]
    node, incl, peri = radians(n0 + n1 * d), radians(i0 + i1 * d), radians(w0 + w1 * d)
    v, r = _orbit_xy(a, e0 + e1 * d, radians((m0 + m1 * d) % 360.0))
    xh = r * (cos(node) * cos(v + peri) - sin(node) * sin(v + peri) * cos(incl))
    yh = r * (sin(node) * cos(v + peri) + cos(node) * sin(v + peri) * cos(incl))
    zh = r * sin(v + peri) * sin(incl)
    # The Sun's geocentric position closes the triangle Earth -> Sun -> planet.
    sv, sr = _orbit_xy(1.0, 0.016709 - 1.151e-9 * d, radians((356.0470 + 0.9856002585 * d) % 360.0))
    sun_lon = sv + radians(282.9404 + 4.70935e-5 * d)
    xg, yg, zg = xh + sr * cos(sun_lon), yh + sr * sin(sun_lon), zh
    eps = radians(23.4393 - 3.563e-7 * d)
    ye = yg * cos(eps) - zg * sin(eps)
    ze = yg * sin(eps) + zg * cos(eps)
    return degrees(atan2(ye, xg)) % 360.0, degrees(atan2(ze, sqrt(xg * xg + ye * ye)))


def target_radec(target: Target, jd: float) -> tuple[float, float]:
    if target.body == 'moon':
        return moon_radec(jd)
    if target.body is not None:
        return planet_radec(target.body, jd)
    return target.ra_hours * 15.0, target.dec


def altaz(ra: float, dec: float, jd: float, site: Site) -> tuple[float, float]:
    """Altitude and azimuth in degrees; azimuth is 0 at north, 90 at east."""
    lst = (280.46061837 + 360.98564736629 * (jd - J2000) + site.longitude) % 360.0
    hour = radians(lst - ra)
    lat, dec_r = radians(site.latitude), radians(dec)
    alt = asin(max(-1.0, min(1.0, sin(lat) * sin(dec_r) + cos(lat) * cos(dec_r) * cos(hour))))
    az = atan2(-cos(dec_r) * sin(hour), sin(dec_r) * cos(lat) - cos(dec_r) * cos(hour) * sin(lat))
    return degrees(alt), degrees(az) % 360.0


def separation(alt1: float, az1: float, alt2: float, az2: float) -> float:
    a1, a2 = radians(alt1), radians(alt2)
    cosine = sin(a1) * sin(a2) + cos(a1) * cos(a2) * cos(radians(az1 - az2))
    return degrees(acos(max(-1.0, min(1.0, cosine))))


# -- derived sky state -------------------------------------------------------------

@dataclass(frozen=True)
class MoonState:
    illumination: float   # 0..1
    waxing: bool
    phase_name: str
    altitude: float
    azimuth: float

    @property
    def glare(self) -> float:
        """Sky brightening from the Moon, 0..100; a set Moon still leaves a little."""
        return 100.0 * self.illumination * (1.0 if self.altitude > 0.0 else 0.12)


def moon_state(moment: datetime, site: Site) -> MoonState:
    jd = julian_day(moment, site)
    sun_ra, sun_dec = sun_radec(jd)
    moon_ra, moon_dec = moon_radec(jd)
    s, m = radians(sun_dec), radians(moon_dec)
    cosine = sin(s) * sin(m) + cos(s) * cos(m) * cos(radians(sun_ra - moon_ra))
    elongation = degrees(acos(max(-1.0, min(1.0, cosine))))
    illumination = (1.0 - cos(radians(elongation))) / 2.0
    moon_lon, _ = _moon_ecliptic(jd)
    n = jd - J2000
    g = radians(357.528 + 0.9856003 * n)
    sun_lon = 280.460 + 0.9856474 * n + 1.915 * sin(g)
    waxing = (degrees(moon_lon) - sun_lon) % 360.0 < 180.0
    alt, az = altaz(moon_ra, moon_dec, jd, site)
    return MoonState(illumination, waxing, _phase_name(illumination, waxing), alt, az)


def _phase_name(illumination: float, waxing: bool) -> str:
    if illumination < 0.03:
        return 'New Moon'
    if illumination > 0.97:
        return 'Full Moon'
    trend = 'Waxing' if waxing else 'Waning'
    if 0.45 <= illumination <= 0.55:
        return 'First Quarter' if waxing else 'Last Quarter'
    return f'{trend} {"Crescent" if illumination < 0.5 else "Gibbous"}'


def sun_altitude(moment: datetime, site: Site) -> float:
    jd = julian_day(moment, site)
    return altaz(*sun_radec(jd), jd, site)[0]


@dataclass(frozen=True)
class DarkWindow:
    start: datetime | None
    end: datetime | None

    @property
    def hours(self) -> float:
        if self.start is None or self.end is None:
            return 0.0
        return (self.end - self.start).total_seconds() / 3600.0

    def describe(self) -> str:
        if self.start is None or self.end is None:
            return 'No astronomical darkness tonight'
        return f'Astronomical dark {self.start:%H:%M} → {self.end:%H:%M}  ({self.hours:.1f} h)'


def dark_window(anchor: datetime, site: Site, step_minutes: int = 10) -> DarkWindow:
    """The span of the night starting at ``anchor`` when the Sun is below -18 degrees."""
    start = end = None
    for index in range(0, 24 * 60 // step_minutes + 1):
        moment = anchor + timedelta(minutes=index * step_minutes)
        if sun_altitude(moment, site) < -18.0:
            if start is None:
                start = moment
            end = moment
        elif start is not None:
            break       # keep only the first contiguous dark run
    return DarkWindow(start, end)


def darkness_factor(sun_alt: float) -> float:
    if sun_alt <= -18.0:
        return 1.0
    if sun_alt >= -6.0:
        return 0.05
    return 0.05 + 0.95 * (-6.0 - sun_alt) / 12.0


# How much each filter suffers from moonlight; narrowband H-alpha barely cares.
MOON_SENSITIVITY = {'L': 1.0, 'R': 0.65, 'G': 0.8, 'B': 1.0, 'Ha': 0.2}
FILTERS = tuple(MOON_SENSITIVITY)


@dataclass(frozen=True)
class Sighting:
    altitude: float
    azimuth: float
    visibility: float     # 0..1
    moon_distance: float


def sight(target: Target, moment: datetime, site: Site, filter_name: str,
          moon: MoonState | None = None) -> Sighting:
    jd = julian_day(moment, site)
    alt, az = altaz(*target_radec(target, jd), jd, site)
    moon = moon if moon is not None else moon_state(moment, site)
    moon_distance = separation(alt, az, moon.altitude, moon.azimuth)
    if alt <= 0.0:
        return Sighting(alt, az, 0.0, moon_distance)
    if target.body == 'moon':
        return Sighting(alt, az, min(1.0, sin(radians(alt)) * 1.5), 0.0)
    altitude_factor = sin(radians(alt)) ** 0.6
    sensitivity = MOON_SENSITIVITY.get(filter_name, 1.0)
    proximity = max(0.0, 1.0 - moon_distance / 120.0)
    penalty = (moon.glare / 100.0) * sensitivity * (0.35 + 0.65 * proximity)
    visibility = altitude_factor * darkness_factor(sun_altitude(moment, site)) * (1.0 - min(0.9, penalty))
    return Sighting(alt, az, max(0.0, min(1.0, visibility)), moon_distance)


def best_moment(target: Target, window: DarkWindow, anchor: datetime, site: Site,
                step_minutes: int = 20) -> tuple[datetime, float]:
    """The moment of the night (dark window if any) when ``target`` stands highest."""
    if window.start is not None and window.end is not None:
        first, last = window.start, window.end
    else:
        first, last = anchor + timedelta(hours=6), anchor + timedelta(hours=18)
    best, best_alt = first, -91.0
    moment = first
    while moment <= last:
        jd = julian_day(moment, site)
        alt, _ = altaz(*target_radec(target, jd), jd, site)
        if alt > best_alt:
            best, best_alt = moment, alt
        moment += timedelta(minutes=step_minutes)
    return best, best_alt


def compass(azimuth: float) -> str:
    points = ('N', 'NNE', 'NE', 'ENE', 'E', 'ESE', 'SE', 'SSE',
              'S', 'SSW', 'SW', 'WSW', 'W', 'WNW', 'NW', 'NNW')
    return points[int((azimuth % 360.0) / 22.5 + 0.5) % 16]
