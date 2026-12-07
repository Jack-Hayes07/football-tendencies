"""
integrations.py - Outside services used by Football Tendencies.

1. Open-Meteo (weather): free public API, no key needed.
2. CSV export: builds a spreadsheet file with Python's csv library.

All outside calls happen here on the server with the requests library.
The browser never talks to outside services directly.
"""

import csv
import io
from datetime import date, timedelta

import requests

REQUEST_TIMEOUT = 10  # seconds; never let a slow service freeze the app

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"


class IntegrationError(Exception):
    """Raised with a friendly message the route can show to the coach."""


# ================================================================ WEATHER

# Open-Meteo returns WMO weather codes. This turns them into words.
WEATHER_CODES = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Freezing fog", 51: "Light drizzle", 53: "Drizzle", 55: "Heavy drizzle",
    56: "Freezing drizzle", 57: "Heavy freezing drizzle", 61: "Light rain", 63: "Rain",
    65: "Heavy rain", 66: "Freezing rain", 67: "Heavy freezing rain", 71: "Light snow",
    73: "Snow", 75: "Heavy snow", 77: "Snow grains", 80: "Light showers", 81: "Showers",
    82: "Heavy showers", 85: "Snow showers", 86: "Heavy snow showers", 95: "Thunderstorm",
    96: "Thunderstorm with hail", 99: "Severe thunderstorm with hail",
}

US_STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa",
    "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
    "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi",
    "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire",
    "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina",
    "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania",
    "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee",
    "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}

FORECAST_DAYS_AHEAD = 15   # Open-Meteo forecasts up to 16 days out (today + 15)
ARCHIVE_LAG_DAYS = 5       # the historical archive runs a few days behind today


def _get_json(url, params):
    """Make one GET request with a timeout and status check, and return the JSON."""
    try:
        response = requests.get(url, params=params, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()  # turns 4xx/5xx responses into an exception
        return response.json()
    except requests.Timeout:
        raise IntegrationError("The weather service took too long to respond. Please try again.")
    except requests.RequestException:
        raise IntegrationError("The weather service is unavailable right now. Please try again later.")
    except ValueError:
        raise IntegrationError("The weather service sent back data that could not be read.")


def geocode_location(location):
    """
    Turn "Auburn, AL" into latitude and longitude with the Open-Meteo geocoding API.
    The text before the comma is searched; the text after it picks the right state or country.
    """
    parts = [part.strip() for part in location.split(",") if part.strip()]
    if not parts:
        raise IntegrationError("Please enter a location such as Auburn, AL.")
    city = parts[0]
    region = parts[1] if len(parts) > 1 else ""

    data = _get_json(GEOCODING_URL, {"name": city, "count": 10, "language": "en", "format": "json"})
    results = data.get("results") or []
    if not results:
        raise IntegrationError(f"Could not find a location named \"{location}\". Try City, State.")

    if region:
        wanted = US_STATES.get(region.upper(), region).lower()
        for place in results:
            if wanted in (str(place.get("admin1", "")).lower(), str(place.get("country", "")).lower(),
                          str(place.get("country_code", "")).lower()):
                return place
    return results[0]  # best match when no region was given or none matched


def classify_weather_date(game_date, today=None):
    """Decide whether a date needs current, forecast or historical weather."""
    today = today or date.today()
    if game_date == today:
        return "current"
    if today < game_date <= today + timedelta(days=FORECAST_DAYS_AHEAD):
        return "forecast"
    if game_date > today + timedelta(days=FORECAST_DAYS_AHEAD):
        return "out_of_range"
    if game_date < date(1940, 1, 1):
        return "out_of_range"
    if game_date <= today - timedelta(days=ARCHIVE_LAG_DAYS):
        return "historical"
    return "recent_past"  # last few days: use the forecast API's stored past data


def coaching_considerations(weather):
    """Turn weather numbers into planning notes. These are considerations, not predictions."""
    notes = []
    wind = weather.get("wind_speed") or 0
    gusts = weather.get("wind_gusts") or 0
    temp = weather.get("temperature")
    # Use the day's high for heat and the low for cold when we have them.
    hottest = weather.get("high") if weather.get("high") is not None else temp
    coldest = weather.get("low") if weather.get("low") is not None else temp
    precip_prob = weather.get("precipitation_probability")
    precip_amount = weather.get("precipitation") or 0
    condition = (weather.get("condition") or "").lower()

    if wind >= 15 or gusts >= 25:
        notes.append("Strong wind may affect deep passing and kicking. Consider which direction to defend and having short passing and run concepts ready.")
    elif wind >= 10:
        notes.append("Moderate wind could affect long throws and field goals. Check direction during warmups.")
    if (precip_prob is not None and precip_prob >= 50) or precip_amount >= 0.1 or any(w in condition for w in ("rain", "drizzle", "shower", "thunder")):
        notes.append("Rain is possible, so ball security matters more. Plan for wet balls, snap exchanges and footing.")
    if "snow" in condition or "freezing" in condition:
        notes.append("Snow or freezing conditions may affect grip and footing. Plan ball handling and cleat choices.")
    if "thunder" in condition:
        notes.append("Thunderstorms are possible. Review the lightning delay policy with officials and staff.")
    if hottest is not None and hottest >= 85:
        notes.append("High temperatures increase hydration needs. Plan water breaks and player rotation.")
    if coldest is not None and coldest <= 40:
        notes.append("Cold temperatures can make the ball harder to grip and kick. Plan sideline warming and ball handling.")
    if not notes:
        notes.append("No major weather concerns in this data. Conditions look manageable for a normal game plan.")
    return notes


def get_game_weather(location, game_date):
    """
    Main weather function used by the /weather route.
    Returns a dictionary describing the weather for the location and date.
    """
    place = geocode_location(location)
    lat, lon = place["latitude"], place["longitude"]
    place_name = ", ".join(str(x) for x in (place.get("name"), place.get("admin1"), place.get("country_code")) if x)
    kind = classify_weather_date(game_date)

    result = {"place": place_name, "latitude": lat, "longitude": lon, "date": game_date.isoformat(), "kind": kind}

    if kind == "out_of_range":
        result["message"] = (
            "Weather is not available for this date yet. Open-Meteo forecasts reach about 16 days ahead. "
            "Check back closer to game day."
        )
        return result

    units = {"temperature_unit": "fahrenheit", "wind_speed_unit": "mph", "precipitation_unit": "inch", "timezone": "auto"}

    if kind == "current":
        params = {
            "latitude": lat, "longitude": lon, **units,
            "current": "temperature_2m,wind_speed_10m,wind_gusts_10m,precipitation,weather_code",
            "daily": "precipitation_probability_max,temperature_2m_max,temperature_2m_min",
            "forecast_days": 1,
        }
        data = _get_json(FORECAST_URL, params)
        current = data.get("current", {})
        daily = data.get("daily", {})
        result.update({
            "label": "Current Weather",
            "temperature": current.get("temperature_2m"),
            "high": _first(daily.get("temperature_2m_max")),
            "low": _first(daily.get("temperature_2m_min")),
            "wind_speed": current.get("wind_speed_10m"),
            "wind_gusts": current.get("wind_gusts_10m"),
            "precipitation": current.get("precipitation"),
            "precipitation_probability": _first(daily.get("precipitation_probability_max")),
            "condition": WEATHER_CODES.get(current.get("weather_code"), "Unknown"),
        })
    else:
        daily_vars = "temperature_2m_max,temperature_2m_min,wind_speed_10m_max,wind_gusts_10m_max,precipitation_sum,weather_code"
        if kind == "forecast":
            daily_vars += ",precipitation_probability_max"
        url = ARCHIVE_URL if kind == "historical" else FORECAST_URL
        params = {"latitude": lat, "longitude": lon, **units, "daily": daily_vars,
                  "start_date": game_date.isoformat(), "end_date": game_date.isoformat()}
        data = _get_json(url, params)
        daily = data.get("daily", {})
        high, low = _first(daily.get("temperature_2m_max")), _first(daily.get("temperature_2m_min"))
        if high is None:
            raise IntegrationError("The weather service has no data for that date and place.")
        result.update({
            "label": "Forecast Weather" if kind == "forecast" else "Historical Weather (recorded)",
            "temperature": round((high + low) / 2, 1) if low is not None else high,
            "high": high,
            "low": low,
            "wind_speed": _first(daily.get("wind_speed_10m_max")),
            "wind_gusts": _first(daily.get("wind_gusts_10m_max")),
            "precipitation": _first(daily.get("precipitation_sum")),
            "precipitation_probability": _first(daily.get("precipitation_probability_max")),
            "condition": WEATHER_CODES.get(_first(daily.get("weather_code")), "Unknown"),
        })

    result["considerations"] = coaching_considerations(result)
    return result


def _first(values):
    """Open-Meteo returns daily values as lists; we only ask for one day."""
    return values[0] if values else None


# ================================================================ CSV EXPORT

CSV_COLUMNS = [
    "id", "quarter", "down", "distance", "yard_line", "field_boundary", "formation", "motion",
    "play_name", "band_number", "play_type", "yards", "rushers", "completed", "touchdown",
    "turnover", "exclude_yards", "clip_number", "created_at",
]


def plays_to_csv(game, plays):
    """Build the CSV file contents (as a string) for one game's plays."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["opponent", "game_date", "location", "home_away"] + CSV_COLUMNS)
    for play in plays:
        row = [game["opponent"], game["game_date"], game["location"], game["home_away"]]
        for column in CSV_COLUMNS:
            value = play[column]
            if column in ("touchdown", "turnover", "exclude_yards"):
                value = "Yes" if value else "No"
            elif column == "completed":
                value = "" if value is None else ("Yes" if value else "No")
            row.append("" if value is None else value)
        writer.writerow(row)
    return output.getvalue()
