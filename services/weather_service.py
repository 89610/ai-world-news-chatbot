"""
Weather service — talks to Open-Meteo (https://open-meteo.com).

Free, no API key required. Two endpoints are used:
  - Geocoding API : place name  -> coordinates
  - Forecast API  : coordinates -> current weather + daily forecast

Results are cached in memory for 10 minutes so repeated page loads are fast
and we stay well inside Open-Meteo's free usage limits.
"""

import time

import requests

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

CACHE_TTL_SECONDS = 600
REQUEST_TIMEOUT = 12

CURRENT_FIELDS = (
    "temperature_2m,relative_humidity_2m,apparent_temperature,is_day,"
    "precipitation,weather_code,pressure_msl,wind_speed_10m,wind_direction_10m"
)
DAILY_FIELDS = (
    "weather_code,temperature_2m_max,temperature_2m_min,"
    "precipitation_probability_max,sunrise,sunset,uv_index_max"
)

# (name, latitude, longitude) — district headquarters
TN_DISTRICTS = [
    ("Ariyalur", 11.14, 79.08), ("Chengalpattu", 12.69, 79.98),
    ("Chennai", 13.08, 80.27), ("Coimbatore", 11.00, 76.96),
    ("Cuddalore", 11.75, 79.77), ("Dharmapuri", 12.13, 78.16),
    ("Dindigul", 10.37, 77.98), ("Erode", 11.34, 77.72),
    ("Kallakurichi", 11.74, 78.96), ("Kancheepuram", 12.83, 79.70),
    ("Kanyakumari", 8.18, 77.43), ("Karur", 10.96, 78.08),
    ("Krishnagiri", 12.52, 78.21), ("Madurai", 9.93, 78.12),
    ("Mayiladuthurai", 11.10, 79.65), ("Nagapattinam", 10.77, 79.84),
    ("Namakkal", 11.22, 78.17), ("Nilgiris", 11.41, 76.69),
    ("Perambalur", 11.23, 78.88), ("Pudukkottai", 10.38, 78.82),
    ("Ramanathapuram", 9.37, 78.83), ("Ranipet", 12.93, 79.33),
    ("Salem", 11.66, 78.15), ("Sivaganga", 9.85, 78.48),
    ("Tenkasi", 8.96, 77.31), ("Thanjavur", 10.79, 79.14),
    ("Theni", 10.01, 77.48), ("Thoothukudi", 8.76, 78.13),
    ("Tiruchirappalli", 10.79, 78.70), ("Tirunelveli", 8.73, 77.70),
    ("Tirupathur", 12.50, 78.57), ("Tiruppur", 11.11, 77.34),
    ("Tiruvallur", 13.14, 79.91), ("Tiruvannamalai", 12.23, 79.07),
    ("Tiruvarur", 10.77, 79.64), ("Vellore", 12.92, 79.13),
    ("Viluppuram", 11.94, 79.49), ("Virudhunagar", 9.59, 77.96),
]

# (name, country, latitude, longitude)
WORLD_CITIES = [
    ("Delhi", "India", 28.61, 77.21), ("Mumbai", "India", 19.08, 72.88),
    ("London", "United Kingdom", 51.51, -0.13), ("Paris", "France", 48.86, 2.35),
    ("Berlin", "Germany", 52.52, 13.41), ("Rome", "Italy", 41.90, 12.50),
    ("Moscow", "Russia", 55.76, 37.62), ("Istanbul", "Turkey", 41.01, 28.98),
    ("Dubai", "UAE", 25.20, 55.27), ("Cairo", "Egypt", 30.04, 31.24),
    ("Nairobi", "Kenya", -1.29, 36.82), ("Johannesburg", "South Africa", -26.20, 28.05),
    ("Beijing", "China", 39.90, 116.41), ("Tokyo", "Japan", 35.68, 139.69),
    ("Seoul", "South Korea", 37.57, 126.98), ("Bangkok", "Thailand", 13.76, 100.50),
    ("Singapore", "Singapore", 1.35, 103.82), ("Sydney", "Australia", -33.87, 151.21),
    ("New York", "USA", 40.71, -74.01), ("Los Angeles", "USA", 34.05, -118.24),
    ("Toronto", "Canada", 43.65, -79.38), ("Mexico City", "Mexico", 19.43, -99.13),
    ("Sao Paulo", "Brazil", -23.55, -46.63), ("Buenos Aires", "Argentina", -34.60, -58.38),
]

# WMO weather codes -> (description, day icon, night icon)  [Bootstrap Icons]
_WMO = {
    0: ("Clear sky", "bi-sun", "bi-moon-stars"),
    1: ("Mainly clear", "bi-cloud-sun", "bi-cloud-moon"),
    2: ("Partly cloudy", "bi-cloud-sun", "bi-cloud-moon"),
    3: ("Overcast", "bi-clouds", "bi-clouds"),
    45: ("Fog", "bi-cloud-fog2", "bi-cloud-fog2"),
    48: ("Freezing fog", "bi-cloud-fog2", "bi-cloud-fog2"),
    51: ("Light drizzle", "bi-cloud-drizzle", "bi-cloud-drizzle"),
    53: ("Drizzle", "bi-cloud-drizzle", "bi-cloud-drizzle"),
    55: ("Heavy drizzle", "bi-cloud-drizzle", "bi-cloud-drizzle"),
    56: ("Freezing drizzle", "bi-cloud-sleet", "bi-cloud-sleet"),
    57: ("Freezing drizzle", "bi-cloud-sleet", "bi-cloud-sleet"),
    61: ("Light rain", "bi-cloud-rain", "bi-cloud-rain"),
    63: ("Rain", "bi-cloud-rain", "bi-cloud-rain"),
    65: ("Heavy rain", "bi-cloud-rain-heavy", "bi-cloud-rain-heavy"),
    66: ("Freezing rain", "bi-cloud-sleet", "bi-cloud-sleet"),
    67: ("Freezing rain", "bi-cloud-sleet", "bi-cloud-sleet"),
    71: ("Light snow", "bi-cloud-snow", "bi-cloud-snow"),
    73: ("Snow", "bi-cloud-snow", "bi-cloud-snow"),
    75: ("Heavy snow", "bi-cloud-snow", "bi-cloud-snow"),
    77: ("Snow grains", "bi-cloud-snow", "bi-cloud-snow"),
    80: ("Light showers", "bi-cloud-rain", "bi-cloud-rain"),
    81: ("Showers", "bi-cloud-rain", "bi-cloud-rain"),
    82: ("Violent showers", "bi-cloud-rain-heavy", "bi-cloud-rain-heavy"),
    85: ("Snow showers", "bi-cloud-snow", "bi-cloud-snow"),
    86: ("Heavy snow showers", "bi-cloud-snow", "bi-cloud-snow"),
    95: ("Thunderstorm", "bi-cloud-lightning-rain", "bi-cloud-lightning-rain"),
    96: ("Thunderstorm, hail", "bi-cloud-lightning-rain", "bi-cloud-lightning-rain"),
    99: ("Thunderstorm, heavy hail", "bi-cloud-lightning-rain", "bi-cloud-lightning-rain"),
}

_cache = {}


class WeatherError(Exception):
    """Raised with a user-friendly message when weather data can't be fetched."""


def _describe(code, is_day=1):
    label, day_icon, night_icon = _WMO.get(code, ("Unknown", "bi-question-circle", "bi-question-circle"))
    return label, (day_icon if is_day else night_icon)


def _cached(key):
    entry = _cache.get(key)
    if entry and time.time() - entry[0] < CACHE_TTL_SECONDS:
        return entry[1]
    return None


def _store(key, value):
    _cache[key] = (time.time(), value)
    return value


def _get_json(url, params):
    try:
        resp = requests.get(url, params=params, timeout=REQUEST_TIMEOUT)
    except requests.exceptions.RequestException:
        raise WeatherError("Could not reach the weather service. Please try again in a moment.")

    if resp.status_code == 429:
        raise WeatherError("The weather service is busy right now. Please try again shortly.")
    if resp.status_code != 200:
        raise WeatherError("The weather service returned an error. Please try again.")

    try:
        return resp.json()
    except ValueError:
        raise WeatherError("The weather service sent an unreadable response.")


def _normalize_current(block):
    code = block.get("weather_code")
    is_day = block.get("is_day", 1)
    label, icon = _describe(code, is_day)
    return {
        "temp": block.get("temperature_2m"),
        "feels_like": block.get("apparent_temperature"),
        "humidity": block.get("relative_humidity_2m"),
        "wind_kmh": block.get("wind_speed_10m"),
        "wind_dir": block.get("wind_direction_10m"),
        "pressure": block.get("pressure_msl"),
        "precipitation": block.get("precipitation"),
        "is_day": bool(is_day),
        "label": label,
        "icon": icon,
        "time": block.get("time"),
    }


def search_places(query):
    """Find places by name anywhere in the world."""
    query = (query or "").strip()
    if len(query) < 2:
        return []

    key = ("search", query.lower())
    hit = _cached(key)
    if hit is not None:
        return hit

    data = _get_json(GEOCODE_URL, {"name": query, "count": 8, "language": "en", "format": "json"})
    places = []
    for item in data.get("results") or []:
        places.append({
            "name": item.get("name"),
            "admin": item.get("admin1") or "",
            "country": item.get("country") or "",
            "lat": item.get("latitude"),
            "lon": item.get("longitude"),
        })
    return _store(key, places)


def get_bulk(kind, places):
    """
    Current weather for many places in ONE request.
    places: list of dicts with name / lat / lon (and optional country).
    """
    key = ("bulk", kind)
    hit = _cached(key)
    if hit is not None:
        return hit

    data = _get_json(FORECAST_URL, {
        "latitude": ",".join(str(p["lat"]) for p in places),
        "longitude": ",".join(str(p["lon"]) for p in places),
        "current": CURRENT_FIELDS,
        "timezone": "auto",
    })
    if isinstance(data, dict):  # a single location comes back as an object
        data = [data]

    results = []
    for place, block in zip(places, data):
        entry = {k: place.get(k) for k in ("name", "country", "lat", "lon")}
        entry.update(_normalize_current(block.get("current") or {}))
        entry["timezone"] = block.get("timezone")
        results.append(entry)
    return _store(key, results)


def get_districts():
    places = [{"name": n, "lat": la, "lon": lo, "country": "Tamil Nadu"} for n, la, lo in TN_DISTRICTS]
    return get_bulk("tn-districts", places)


def get_world():
    places = [{"name": n, "country": c, "lat": la, "lon": lo} for n, c, la, lo in WORLD_CITIES]
    return get_bulk("world", places)


def get_detail(lat, lon):
    """Current conditions plus a 5-day forecast for one location."""
    key = ("detail", round(lat, 2), round(lon, 2))
    hit = _cached(key)
    if hit is not None:
        return hit

    data = _get_json(FORECAST_URL, {
        "latitude": lat,
        "longitude": lon,
        "current": CURRENT_FIELDS,
        "daily": DAILY_FIELDS,
        "forecast_days": 5,
        "timezone": "auto",
    })

    daily = data.get("daily") or {}
    days = []
    for i, date in enumerate(daily.get("time") or []):
        label, icon = _describe(daily["weather_code"][i], 1)
        days.append({
            "date": date,
            "label": label,
            "icon": icon,
            "max": daily["temperature_2m_max"][i],
            "min": daily["temperature_2m_min"][i],
            "rain_chance": daily["precipitation_probability_max"][i],
            "sunrise": daily["sunrise"][i],
            "sunset": daily["sunset"][i],
            "uv": daily["uv_index_max"][i],
        })

        result = {
        "current": _normalize_current(data.get("current") or {}),
        "days": days,
        "timezone": data.get("timezone"),
    }
    return _store(key, result)