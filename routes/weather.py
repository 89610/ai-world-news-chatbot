"""
Weather routes.

  GET /weather                 the weather page
  GET /api/weather/districts   all Tamil Nadu districts
  GET /api/weather/world       major world cities
  GET /api/weather/search?q=   find any place by name
  GET /api/weather/detail      full details + 5-day forecast for lat/lon
"""

from flask import Blueprint, jsonify, render_template, request

from services import weather_service
from services.weather_service import WeatherError

weather_bp = Blueprint("weather", __name__)


def _ok(**payload):
    return jsonify({"ok": True, **payload})


def _fail(message, status=502):
    return jsonify({"ok": False, "error": message}), status


@weather_bp.route("/weather")
def weather_page():
    return render_template("weather.html")


@weather_bp.route("/api/weather/districts")
def districts():
    try:
        return _ok(places=weather_service.get_districts())
    except WeatherError as exc:
        return _fail(str(exc))


@weather_bp.route("/api/weather/world")
def world():
    try:
        return _ok(places=weather_service.get_world())
    except WeatherError as exc:
        return _fail(str(exc))


@weather_bp.route("/api/weather/search")
def search():
    query = request.args.get("q", "")
    try:
        return _ok(places=weather_service.search_places(query))
    except WeatherError as exc:
        return _fail(str(exc))


@weather_bp.route("/api/weather/detail")
def detail():
    try:
        lat = float(request.args.get("lat", ""))
        lon = float(request.args.get("lon", ""))
    except ValueError:
        return _fail("Invalid location.", 400)

    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return _fail("Invalid location.", 400)

    try:
        return _ok(weather=weather_service.get_detail(lat, lon))
    except WeatherError as exc:
        return _fail(str(exc))