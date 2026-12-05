"""Address-to-route and Street View collection for walking and biking.

Coordinates always use (latitude, longitude). Sampling spacing is in feet.
Requires requests and python-dotenv. Set GOOGLE_MAPS_API_KEY in .env beside
this file. The module makes API calls only when its functions are called.
Example:
    route, distance_meters, duration_seconds = return_route(origin, destination, "walking")
    points = transform_route(route, "walking")
    files = get_images(points, origin, destination, "walking")
"""

import csv
import json
import os
import re
import tempfile
import time
from math import asin, atan2, cos, degrees, isfinite, radians, sin, sqrt
from pathlib import Path

import requests
from dotenv import load_dotenv

PROJECT_FOLDER = Path(__file__).resolve().parent
load_dotenv(PROJECT_FOLDER / ".env")
GOOGLE_MAPS_API_KEY = os.getenv("GOOGLE_MAPS_API_KEY")
MODE_SETTINGS = {
    "walking": {"google_mode": "WALK", "spacing": 100, "heading": 40},
    "biking": {"google_mode": "BICYCLE", "spacing": 150, "heading": 15},
}
TURN_THRESHOLD_DEGREES = 30
IMAGE_SETTINGS = {"pitch": -5, "fov": 100, "size": "600x400", "radius": 50,
                  "source": "outdoor"}
NEIGHBORHOOD_COLORS = {
    "Airport District": "salmon", "Downtown SLO": "blue", "Foothill": "cadetblue",
    "Laguna": "purple", "Laguna Lake": "purple", "LoBro": "darkred",
    "LoHI": "green", "SLO South": "darkgreen", "Mojo": "orange", "RR": "brown",
}


def _settings(mode):
    mode = mode.strip().lower()
    if mode not in MODE_SETTINGS:
        raise ValueError("mode must be 'walking' or 'biking'.")
    return MODE_SETTINGS[mode]


def _points(route):
    """Validate coordinates and remove consecutive duplicate points."""
    points = []
    for point in route:
        if len(point) != 2:
            raise ValueError("Each point must contain latitude and longitude.")
        latitude, longitude = map(float, point)
        if not (isfinite(latitude) and isfinite(longitude)
                and -90 <= latitude <= 90 and -180 <= longitude <= 180):
            raise ValueError("Route contains invalid latitude/longitude coordinates.")
        if not points or points[-1] != (latitude, longitude):
            points.append((latitude, longitude))
    if not points:
        raise ValueError("Route must contain at least one point.")
    return points


def convert_address(address, api_key=None):
    """Geocode an address and return a (latitude, longitude) tuple."""
    if not isinstance(address, str) or not address.strip():
        raise ValueError("Provide a nonempty address.")
    key = api_key or GOOGLE_MAPS_API_KEY
    if not key:
        raise ValueError("Set GOOGLE_MAPS_API_KEY in .env or pass api_key.")
    response = requests.get(
        "https://maps.googleapis.com/maps/api/geocode/json",
        params={"address": address, "key": key},
        timeout=30,
    )
    response.raise_for_status()
    data = response.json()
    if data.get("status") != "OK" or not data.get("results"):
        raise ValueError(f"Could not geocode {address!r}: {data.get('status', 'UNKNOWN')}")
    location = data["results"][0]["geometry"]["location"]
    return location["lat"], location["lng"]


def return_route(origin_address, destination_address, mode="walking", api_key=None):
    """Accept addresses or (latitude, longitude) pairs; return route, distance, duration."""
    settings = _settings(mode)
    key = api_key or GOOGLE_MAPS_API_KEY
    if not key:
        raise ValueError("Set GOOGLE_MAPS_API_KEY in .env or pass api_key.")
    origin = convert_address(origin_address, api_key=key) if isinstance(origin_address, str) else _points([origin_address])[0]
    destination = convert_address(destination_address, api_key=key) if isinstance(destination_address, str) else _points([destination_address])[0]
    # Google takes latitude/longitude objects and returns a GeoJSON route.
    response = requests.post(
        "https://routes.googleapis.com/directions/v2:computeRoutes",
        headers={
            "X-Goog-Api-Key": key,
            "X-Goog-FieldMask": (
                "routes.polyline.geoJsonLinestring,routes.distanceMeters,routes.duration"
            ),
        },
        json={
            "origin": {"location": {"latLng": {
                "latitude": origin[0], "longitude": origin[1],
            }}},
            "destination": {"location": {"latLng": {
                "latitude": destination[0], "longitude": destination[1],
            }}},
            "travelMode": settings["google_mode"],
            "polylineQuality": "HIGH_QUALITY",
            "polylineEncoding": "GEO_JSON_LINESTRING",
        },
        timeout=30,
    )
    response.raise_for_status()
    routes = response.json().get("routes", [])
    if not routes:
        raise ValueError("Google did not return a route for these addresses.")
    coordinates = routes[0]["polyline"]["geoJsonLinestring"]["coordinates"]
    # GeoJSON uses longitude first. All functions in this file use latitude first.
    points = _points([(latitude, longitude) for longitude, latitude in coordinates])
    distance_meters = routes[0]["distanceMeters"]
    duration_seconds = float(routes[0]["duration"].removesuffix("s"))
    return points, distance_meters, duration_seconds


def _distance(start, end):
    """Distance between two coordinates in meters, using the haversine formula."""
    latitude_1, longitude_1 = map(radians, start)
    latitude_2, longitude_2 = map(radians, end)
    value = (
        sin((latitude_2 - latitude_1) / 2) ** 2
        + cos(latitude_1) * cos(latitude_2)
        * sin((longitude_2 - longitude_1) / 2) ** 2
    )
    return 2 * 6_371_008.8 * asin(sqrt(min(1.0, value)))


def _heading(start, end):
    """Compass direction in degrees, clockwise from north."""
    latitude_1, longitude_1 = map(radians, start)
    latitude_2, longitude_2 = map(radians, end)
    longitude_change = longitude_2 - longitude_1
    x = sin(longitude_change) * cos(latitude_2)
    y = (cos(latitude_1) * sin(latitude_2)
         - sin(latitude_1) * cos(latitude_2) * cos(longitude_change))
    return degrees(atan2(x, y)) % 360


def transform_route(route, mode="walking", headings=None, metadata=None):
    """Return points every 100 ft walking / 150 ft biking, plus >=30° turns.

    Spacing is measured along the full route. Endpoints are always included.
    Turn points can fall between regular points. Nearby regular intervals are
    merged with turns or endpoints, but distinct turns and endpoints are kept.
    Optionally fills headings with the corresponding full-route segment bearings.
    """
    settings = _settings(mode)
    points = _points(route)
    if len(points) == 1:
        if headings is not None:
            headings.append(0.0)
        if metadata is not None:
            metadata.append({"distance_along_route_meters": 0.0, "selection_reason": "origin+destination"})
        return points
    spacing = settings["spacing"] * 0.3048

    # Store each point's distance from the origin so we can sample the route.
    distances = [0.0]
    for start, end in zip(points, points[1:]):
        distances.append(distances[-1] + _distance(start, end))

    # Each selection stores (distance along route, coordinates, priority).
    # Endpoints have priority 2, turns 1, and regular intervals 0.
    selections = [(0.0, points[0], 2, _heading(points[0], points[1])),
                  (distances[-1], points[-1], 2, _heading(points[-2], points[-1]))]
    segment = 0
    target = spacing
    while target < distances[-1]:
        while distances[segment + 1] < target:
            segment += 1
        fraction = ((target - distances[segment])
                    / (distances[segment + 1] - distances[segment]))
        start, end = points[segment:segment + 2]
        point = (
            start[0] + fraction * (end[0] - start[0]),
            start[1] + fraction * (end[1] - start[1]),
        )
        selections.append((target, point, 0, _heading(start, end)))
        target += spacing

    for index in range(1, len(points) - 1):
        incoming = _heading(points[index - 1], points[index])
        outgoing = _heading(points[index], points[index + 1])
        turn = abs((outgoing - incoming + 180) % 360 - 180)
        if turn >= TURN_THRESHOLD_DEGREES:
            selections.append((distances[index], points[index], 1, outgoing))

    selections.sort(key=lambda selection: selection[0])
    selected = []
    for selection in selections:
        # Keep both endpoints even for a route shorter than one meter.
        if (selected and selection[0] - selected[-1][0] < 1
                and min(selection[2], selected[-1][2]) == 0):
            if selection[2] > selected[-1][2]:
                selected[-1] = selection
        else:
            selected.append(selection)
    if headings is not None:
        headings.extend(selection[3] for selection in selected)
    if metadata is not None:
        for index, selection in enumerate(selected):
            reason = "origin" if index == 0 else "destination" if index == len(selected) - 1 else "turn" if selection[2] == 1 else "interval"
            metadata.append({"distance_along_route_meters": selection[0], "selection_reason": reason})
    return [selection[1] for selection in selected]


class _TemporaryStreetViewError(RuntimeError):
    """A temporary Street View failure that persisted after retries."""


def _streetview_request(url, params, metadata=False):
    """Try once, plus up to three retries for temporary failures."""
    for attempt in range(4):
        try:
            response = requests.get(url, params=params, timeout=30)
            if response.status_code in {500, 502, 503, 504}:
                reason = f"HTTP {response.status_code}"
            elif metadata and response.status_code == 200 and response.json().get("status") == "UNKNOWN_ERROR":
                reason = "UNKNOWN_ERROR"
            else:
                return response
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as error:
            reason = type(error).__name__
        if attempt < 3:
            time.sleep(2 ** attempt)
    raise _TemporaryStreetViewError(reason)


def get_images(route, origin_address, destination_address, mode="walking",
               api_key=None, output_folder=None, records=None, headings=None, previous=None):
    """Download images and return their paths; optionally populate point records.

    Saves under Test Routes/<mode>/<origin address> - <destination address>/.
    Filenames contain requested latitude, longitude, absolute camera heading,
    and Google's imagery capture date. Imagery without a capture date is skipped.
    Heading uses the supplied full-route bearings when available, otherwise
    the next sampled point (the final point uses the incoming segment).
    Exact matching saved point records and files are reused. Unavailable imagery is skipped.
    Temporary API failures are retried, then recorded and skipped if they persist.
    """
    settings = _settings(mode)
    mode = mode.strip().lower()
    points = _points(route)
    if headings is not None and len(headings) != len(points):
        raise ValueError("Each point needs one route heading.")
    address_names = []
    for address in (origin_address, destination_address):
        if not isinstance(address, str) or not address.strip():
            raise ValueError("Provide nonempty origin and destination addresses.")
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", address.strip()).strip(". ")
        if not name:
            raise ValueError("Address cannot be used as a folder name.")
        address_names.append(name)
    folder_name = " - ".join(address_names)
    key = api_key or GOOGLE_MAPS_API_KEY
    if not key:
        raise ValueError("Set GOOGLE_MAPS_API_KEY in .env or pass api_key.")
    root = Path(output_folder) if output_folder is not None else PROJECT_FOLDER / "Test Routes"
    folder = root / mode / folder_name
    folder.mkdir(parents=True, exist_ok=True)
    saved_images = []
    if records is None:
        records = []
    previous = {r["point_index"]: r for r in (previous or [])}

    for index, (latitude, longitude) in enumerate(points):
        if headings is not None:
            route_heading = headings[index]
        elif len(points) == 1:
            route_heading = 0.0
        else:
            start, end = points[index:index + 2] if index < len(points) - 1 else points[-2:]
            route_heading = _heading(start, end)
        heading = (route_heading + settings["heading"]) % 360
        record = {"point_index": index, "latitude": latitude, "longitude": longitude,
                  "route_heading": route_heading, "camera_heading": heading, "pitch": IMAGE_SETTINGS["pitch"], "status": "pending",
                  "image_filenames": []}
        records.append(record)
        cached = previous.get(index, {})
        names = cached.get("image_filenames", [])
        if (cached.get("status") == "saved" and names
                and all(cached.get(k) == record[k] for k in
                        ("latitude", "longitude", "camera_heading", "pitch"))
                and all((folder / Path(name).name).is_file() and
                        (folder / Path(name).name).stat().st_size for name in names)):
            record.update(cached)
            saved_images.extend(folder / Path(name).name for name in names)
            continue
        try:
            response = _streetview_request(
                "https://maps.googleapis.com/maps/api/streetview/metadata",
                params={"location": f"{latitude},{longitude}", "source": IMAGE_SETTINGS["source"],
                        "radius": IMAGE_SETTINGS["radius"], "key": key},
                metadata=True,
            )
            response.raise_for_status()
            metadata = response.json()
            status = metadata.get("status", "UNKNOWN")
            if status in {"ZERO_RESULTS", "NOT_FOUND"}:
                record["status"] = "unavailable"
                continue
            if status != "OK":
                raise RuntimeError(f"Street View metadata failed at point {index}: {status}")
            location = metadata["location"]
            capture_date = metadata.get("date")
            record.update(panorama_id=metadata["pano_id"], capture_date=metadata.get("date"),
                          image_latitude=location["lat"], image_longitude=location["lng"],
                          image_offset_meters=_distance((latitude, longitude),
                                                        (location["lat"], location["lng"])))
            if not capture_date:
                record["status"] = "capture_date_unavailable"
                continue
            if not re.fullmatch(r"\d{4}(?:-(0[1-9]|1[0-2]))?", capture_date):
                raise ValueError("Unexpected Street View capture date format.")
            image_path = folder / (
                f"{index:04d}_{latitude:.6f}_{longitude:.6f}_heading-{heading:.2f}_{capture_date}.jpg"
            )
            if not image_path.exists() or image_path.stat().st_size == 0:
                response = _streetview_request(
                    "https://maps.googleapis.com/maps/api/streetview",
                    params={"pano": metadata["pano_id"], "heading": heading,
                            "size": IMAGE_SETTINGS["size"], "pitch": IMAGE_SETTINGS["pitch"],
                            "fov": IMAGE_SETTINGS["fov"],
                            "return_error_code": "true", "key": key},
                )
                if response.status_code == 404:
                    record["status"] = "unavailable"
                    continue
                response.raise_for_status()
                if not response.headers.get("Content-Type", "").lower().startswith("image/"):
                    raise RuntimeError("Street View did not return an image.")
                temporary_path = None
                try:
                    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as temporary:
                        temporary_path = Path(temporary.name)
                        temporary.write(response.content)
                    temporary_path.replace(image_path)
                finally:
                    if temporary_path is not None:
                        temporary_path.unlink(missing_ok=True)
            record.update(status="saved", image_filenames=[image_path.name])
            saved_images.append(image_path)
        except _TemporaryStreetViewError as error:
            record.update(status="error", image_error=str(error))
            print(f"Point {index}: {error} after retries; skipping.", flush=True)
        except Exception as error:
            record.update(status="error", image_error=type(error).__name__)
            raise
    return saved_images


def load_saved_routes(mode, base=PROJECT_FOLDER, include_legacy=True):
    """Read saved route JSON and photos for both the map and dashboard. No API calls."""
    mode = mode.lower()
    _settings(mode)
    base = Path(base)
    routes = {}
    for path in sorted((base / "Test Routes" / mode).glob("*/route_data.json")):
        data = json.loads(path.read_text())
        images = {image["point_index"]: image for image in data.get("images", [])}
        locations = []
        for index, (lat, lon) in enumerate(data["image_points"]):
            point = dict(data["point_metadata"][index])
            image = images.get(index, {})
            paths = [path.parent / Path(name).name for name in image.get("image_filenames", [])]
            point.update(image, latitude=lat, longitude=lon, location_index=index,
                         elevation_meters=data["elevations_meters"][index],
                         elevation_resolution_meters=data["elevation_resolution_meters"][index],
                         photo=next((p for p in paths if p.is_file()), None))
            locations.append(point)
        data["image_points"] = locations
        data["settings"] = {k: data[k] for k in ("spacing_feet", "heading_offset_degrees")}
        routes[data["route_id"]] = data

    if include_legacy:
        legacy_base = base / "Old" if (base / "Old").is_dir() else base
        summary = legacy_base / "saved_route_points" / f"{mode}_routes.json"
        summaries = {r["route_id"]: r for r in json.loads(summary.read_text())["routes"]} if summary.is_file() else {}
        for path in sorted((legacy_base / f"{mode.title()} Photos").glob("*/route_points.json")):
            data = json.loads(path.read_text())
            if data["route_id"] in routes:
                continue
            manifest = path.with_name("point_images.csv")
            photos = {}
            if manifest.is_file():
                with manifest.open(newline="", encoding="utf-8-sig") as file:
                    photos = {(round(float(r["latitude"]), 6), round(float(r["longitude"]), 6)): r
                              for r in csv.DictReader(file)}
            for point in data["image_points"]:
                row = photos.get((round(point["latitude"], 6), round(point["longitude"], 6)), {})
                filename = row.get("image_filename")
                photo = path.parent / Path(filename).name if filename else None
                point["photo"] = photo if photo and photo.is_file() else None
            old = summaries.get(data["route_id"], {})
            if old.get("route_points") == data["route_points"]:
                data["distance_meters"] = old["distance_meters"]
                data["duration_seconds"] = float(old["duration"].rstrip("s"))
            else:
                data["distance_meters"] = data["image_points"][-1]["distance_along_route_meters"]
                data["duration_seconds"] = None
            data["legacy"] = True
            routes[data["route_id"]] = data
    return dict(sorted(routes.items()))
