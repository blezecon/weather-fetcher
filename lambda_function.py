"""
Weather Fetcher: AWS Lambda behind API Gateway.

    GET /weather?city=Kolkata,IN

Required environment variables:
    OWM_API_KEY - OpenWeatherMap API key
"""

import json
import os
import urllib.error
import urllib.parse
import urllib.request

from typing import Any

API_URL = "https://api.openweathermap.org/data/2.5/weather"
TIMEOUT = 5  # seconds
HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",  # tighten to your domain in prod
}

def get_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        print(f"[ERROR] Missing environment variable: {name}")
        raise RuntimeError(f"{name} is not set")
    return value

def get_city(event: dict[str, Any]) -> str:
    params = event.get("queryStringParameters") or {}
    city = (params.get("city") or "").strip()
    if not city:
        raise ValueError("Missing 'city' query parameter, e.g. ?city=Kolkata,IN")
    return city

def fetch_weather(city: str, api_key: str) -> dict[str, Any]:
    query = urllib.parse.urlencode({"q": city, "appid": api_key, "units": "metric"})
    try:
        with urllib.request.urlopen(f"{API_URL}?{query}", timeout=TIMEOUT) as res:
            return json.load(res)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise LookupError(f"City '{city}' not found") from exc
        print(f"[ERROR] Provider returned HTTP {exc.code}.")
        raise ConnectionError("Weather provider failed") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        print(f"[ERROR] Provider request failed: {exc}")
        raise ConnectionError("Weather provider unreachable") from exc

def format_weather(data: dict[str, Any]) -> dict[str, Any]:
    try:
        return {
            "city":         data["name"],
            "country":      data["sys"]["country"],
            "temp_c":       data["main"]["temp"],
            "feels_like_c": data["main"]["feels_like"],
            "humidity":     data["main"]["humidity"],
            "condition":    data["weather"][0]["description"],
            "wind_mps":     data["wind"]["speed"],
        }
    except (KeyError, IndexError, TypeError) as exc:
        print(f"[ERROR] Unexpected provider response: {exc!r}")
        raise ConnectionError("Weather provider returned bad data") from exc

def build_response(status: int, body: dict[str, Any]) -> dict[str, Any]:
    return {"statusCode": status, "headers": HEADERS, "body": json.dumps(body)}

def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    try:
        api_key = get_env("OWM_API_KEY")
        city    = get_city(event)
        weather = format_weather(fetch_weather(city, api_key))
        print(f"[INFO] Weather fetched for {city}.")
        return build_response(200, weather)
    except ValueError as exc:       # bad input
        return build_response(400, {"error": str(exc)})
    except LookupError as exc:      # unknown city
        return build_response(404, {"error": str(exc)})
    except ConnectionError as exc:  # provider problems
        return build_response(502, {"error": str(exc)})
    except RuntimeError:            # our own misconfiguration
        return build_response(500, {"error": "Server misconfigured"})
    except Exception as exc:        # last-resort safety net
        print(f"[ERROR] Unhandled error: {exc!r}")
        return build_response(500, {"error": "Internal server error"})