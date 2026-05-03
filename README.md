# MyWeather (Flask + NOAA/NWS)

Simple local weather app that demonstrates building with AI assistance.

It uses the official NOAA / National Weather Service API at [api.weather.gov](https://api.weather.gov/) to fetch basic “current-style” conditions (first forecast period) and upcoming forecast periods.

## Features

- Landing page that tries **browser geolocation** first
- Fallback: enter a **5-digit US ZIP code**
- Clean UI: light colors, rounded corners
- Flask backend proxies NOAA requests and normalizes output for the UI

## How it works (API flow)

1. Browser provides **lat/lon** (geolocation) OR user provides **ZIP**
2. If ZIP: server geocodes ZIP → lat/lon via the **US Census Geocoder**
3. Server calls NOAA/NWS:
   - `GET https://api.weather.gov/points/{lat},{lon}`
   - Follow `properties.forecast` URL → forecast periods
4. Browser renders the response

## Run locally (Docker recommended)

From this folder:

```bash
docker compose up --build
```

Open `http://localhost:5000`.

Stop:

```bash
docker compose down
```

### Optional: set a contact for the NOAA User-Agent

NOAA/NWS requests ask for a descriptive `User-Agent`. You can set:

```bash
export USER_AGENT_CONTACT="your-email@example.com"
docker compose up --build
```

(You can also set it to your GitHub repo URL.)

## Run locally (no Docker)

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Open `http://localhost:5000`.

## Deploy notes (simple)

- This app is designed for local use. For an easy “deploy anywhere” approach, build and run the container on any Docker host:

```bash
docker build -t myweather:local .
docker run --rm -p 5000:5000 -e USER_AGENT_CONTACT="your-email@example.com" myweather:local
```

- For production, you’d typically run Flask behind a production WSGI server (e.g. gunicorn) and a reverse proxy, and consider caching + rate limits.

## Troubleshooting

- **Geolocation doesn’t prompt**: browsers generally require `localhost` or HTTPS for geolocation APIs.
- **Non‑US location**: `api.weather.gov` is US-focused; some coordinates may not resolve.
- **ZIP fails**: only US 5-digit ZIP codes are supported; geocoding depends on the Census response.

## Credits

- Weather data: NOAA/NWS via [api.weather.gov](https://api.weather.gov/)
- ZIP geocoding: US Census Geocoder
