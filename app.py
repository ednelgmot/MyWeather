import os
import re
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple, Union

import requests
from flask import Flask, jsonify, render_template, request


app = Flask(__name__)


ZIP_RE = re.compile(r"^\d{5}$")
ZIP_DIGITS_RE = re.compile(r"\D+")


@dataclass(frozen=True)
class WeatherPayload:
    location_name: str
    latitude: float
    longitude: float
    updated: Optional[str]
    current: Dict[str, Any]
    periods: list[Dict[str, Any]]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "location": {
                "name": self.location_name,
                "lat": self.latitude,
                "lon": self.longitude,
            },
            "updated": self.updated,
            "current": self.current,
            "periods": self.periods,
        }


def _user_agent() -> str:
    contact = (os.getenv("USER_AGENT_CONTACT") or "").strip()
    if contact:
        return f"MyWeather (local demo; {contact})"
    return "MyWeather (local demo)"


def _http_get_json(url: str, *, timeout_s: float = 10.0) -> Dict[str, Any]:
    headers = {
        "User-Agent": _user_agent(),
        "Accept": "application/geo+json, application/json;q=0.9, */*;q=0.1",
    }
    resp = requests.get(url, headers=headers, timeout=timeout_s)
    if not resp.ok:
        raise RuntimeError(f"Upstream error {resp.status_code} from {url}")
    return resp.json()


def _http_get_json_with_params(
    url: str, *, params: Dict[str, Any], timeout_s: float = 10.0
) -> Dict[str, Any]:
    headers = {
        "User-Agent": _user_agent(),
        "Accept": "application/json;q=0.9, */*;q=0.1",
    }
    resp = requests.get(url, headers=headers, params=params, timeout=timeout_s)
    if not resp.ok:
        raise RuntimeError(f"Upstream error {resp.status_code} from {resp.url}")
    return resp.json()


def _geocode_zip(zip_code: str) -> Tuple[float, float]:
    # ZIP -> lat/lon
    #
    # Primary: Zippopotam.us (simple and reliable for ZIP-only inputs; no key)
    # Fallback: US Census Geocoder (keyless)
    zip_url = f"https://api.zippopotam.us/us/{zip_code}"
    try:
        zip_json = _http_get_json(zip_url)
        places = zip_json.get("places", []) if isinstance(zip_json, dict) else []
        if places and isinstance(places[0], dict):
            lat_s = places[0].get("latitude")
            lon_s = places[0].get("longitude")
            if isinstance(lat_s, str) and isinstance(lon_s, str):
                return float(lat_s), float(lon_s)
    except Exception:
        # Fall back to Census below
        pass

    # US Census Geocoder fallback. Returns lon/lat under coordinates.x/y.
    geo_url = "https://geocoding.geo.census.gov/geocoder/geographies/onelineaddress"
    loc_url = "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress"

    def _extract_lat_lon(data: Dict[str, Any]) -> Optional[Tuple[float, float]]:
        matches = data.get("result", {}).get("addressMatches", []) if isinstance(data, dict) else []
        if not matches:
            return None
        coords = matches[0].get("coordinates", {}) if isinstance(matches[0], dict) else {}
        lon = coords.get("x")
        lat = coords.get("y")
        if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
            return None
        return float(lat), float(lon)

    geo_data = _http_get_json_with_params(
        geo_url,
        params={
            "address": f"{zip_code}, USA",
            "benchmark": "2020",
            "vintage": "2020",
            "format": "json",
        },
    )
    coords = _extract_lat_lon(geo_data)
    if coords is not None:
        return coords

    loc_data = _http_get_json_with_params(
        loc_url,
        params={
            "address": f"{zip_code}, USA",
            "benchmark": "2020",
            "format": "json",
        },
    )
    coords = _extract_lat_lon(loc_data)
    if coords is not None:
        return coords

    raise ValueError("ZIP code could not be located by the geocoder.")


def _validate_lat_lon(lat: Union[int, float], lon: Union[int, float]) -> Tuple[float, float]:
    lat_f = float(lat)
    lon_f = float(lon)
    if not (-90.0 <= lat_f <= 90.0) or not (-180.0 <= lon_f <= 180.0):
        raise ValueError("Latitude/longitude out of range")
    return lat_f, lon_f


def _format_location_name(points_json: Dict[str, Any], lat: float, lon: float) -> str:
    props = points_json.get("properties", {}) if isinstance(points_json, dict) else {}
    rel = props.get("relativeLocation", {}).get("properties", {})
    city = rel.get("city")
    state = rel.get("state")
    if isinstance(city, str) and isinstance(state, str) and city and state:
        return f"{city}, {state}"
    return f"{lat:.4f}, {lon:.4f}"


def _normalize_period(p: Dict[str, Any]) -> Dict[str, Any]:
    # Keep only fields we use in the UI.
    return {
        "name": p.get("name"),
        "startTime": p.get("startTime"),
        "endTime": p.get("endTime"),
        "temperature": p.get("temperature"),
        "temperatureUnit": p.get("temperatureUnit"),
        "windSpeed": p.get("windSpeed"),
        "windDirection": p.get("windDirection"),
        "shortForecast": p.get("shortForecast"),
        "detailedForecast": p.get("detailedForecast"),
        "icon": p.get("icon"),
        "isDaytime": p.get("isDaytime"),
        "probabilityOfPrecipitation": (p.get("probabilityOfPrecipitation") or {}).get(
            "value"
        ),
        "relativeHumidity": (p.get("relativeHumidity") or {}).get("value"),
    }


def _fetch_noaa_forecast(lat: float, lon: float) -> WeatherPayload:
    points = _http_get_json(f"https://api.weather.gov/points/{lat},{lon}")
    props = points.get("properties", {}) if isinstance(points, dict) else {}
    forecast_url = props.get("forecast")
    if not isinstance(forecast_url, str) or not forecast_url:
        raise RuntimeError("NOAA points response missing forecast URL")

    forecast = _http_get_json(forecast_url)
    fprops = forecast.get("properties", {}) if isinstance(forecast, dict) else {}
    periods = fprops.get("periods", [])
    if not isinstance(periods, list) or not periods:
        raise RuntimeError("NOAA forecast response missing periods")

    normalized_periods = [_normalize_period(p) for p in periods if isinstance(p, dict)]
    current_like = normalized_periods[0] if normalized_periods else {}

    return WeatherPayload(
        location_name=_format_location_name(points, lat, lon),
        latitude=lat,
        longitude=lon,
        updated=fprops.get("updated") if isinstance(fprops.get("updated"), str) else None,
        current=current_like,
        periods=normalized_periods[:14],
    )


@app.get("/")
def index():
    return render_template("index.html")


@app.post("/api/weather")
def api_weather():
    body: Any = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return jsonify({"error": "Invalid JSON body"}), 400

    try:
        if "zip" in body:
            zip_raw = str(body.get("zip") or "").strip()
            zip_digits = ZIP_DIGITS_RE.sub("", zip_raw)[:5]
            if not ZIP_RE.match(zip_digits):
                return jsonify({"error": "ZIP must be a 5-digit US ZIP code"}), 400
            lat, lon = _geocode_zip(zip_digits)
        else:
            if "lat" not in body or "lon" not in body:
                return jsonify({"error": "Provide either {lat, lon} or {zip}"}), 400
            lat, lon = _validate_lat_lon(body["lat"], body["lon"])

        payload = _fetch_noaa_forecast(lat, lon)
        return jsonify(payload.to_dict())
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        return jsonify({"error": str(e)}), 502


if __name__ == "__main__":
    # For local non-Docker runs: `python app.py`
    port = int(os.getenv("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=True)
