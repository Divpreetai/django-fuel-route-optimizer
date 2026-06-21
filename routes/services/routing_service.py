import requests
from django.core.cache import cache

OSRM_BASE_URL = "https://router.project-osrm.org/route/v1/driving"

def get_route(start_coords, finish_coords):
    """
    Fetch the driving route between start and finish coordinates from OSRM.
    start_coords and finish_coords format:
    {
        "lat": 40.7128,
        "lon": -74.0060
    }
    """
    cache_key = (
        f"route:{start_coords['lat']}:{start_coords['lon']}:"
        f"{finish_coords['lat']}:{finish_coords['lon']}"
    )

    cached = cache.get(cache_key)
    if cached:
        return cached

    url = (
        f"{OSRM_BASE_URL}/"
        f"{start_coords['lon']},{start_coords['lat']};"
        f"{finish_coords['lon']},{finish_coords['lat']}"
    )

    params = {
        "overview": "full",
        "geometries": "geojson",
    }

    response = requests.get(url, params=params, timeout=20)
    response.raise_for_status()

    data = response.json()

    if data.get("code") != "Ok":
        raise ValueError("Could not calculate route.")

    route = data["routes"][0]

    result = {
        "distance_miles": route["distance"] / 1609.344,
        "duration_seconds": route["duration"],
        "coordinates": route["geometry"]["coordinates"],
    }

    cache.set(cache_key, result, timeout=60 * 60 * 24)  # Cache for 24 hours

    return result
