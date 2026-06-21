import requests
from django.core.cache import cache

def geocode_location(location):
    """
    Geocode a string location (within USA) to latitude/longitude.
    Uses OSM Nominatim with caching.
    """
    cache_key = f"geocode:{location.lower().strip()}"
    cached = cache.get(cache_key)

    if cached:
        return cached

    url = "https://nominatim.openstreetmap.org/search"

    params = {
        "q": location,
        "format": "json",
        "limit": 1,
        "countrycodes": "us",
    }

    headers = {
        "User-Agent": "fuel-route-optimizer-assignment"
    }

    response = requests.get(url, params=params, headers=headers, timeout=15)
    response.raise_for_status()

    results = response.json()

    if not results:
        raise ValueError(f"Could not geocode location: {location}")

    result = {
        "lat": float(results[0]["lat"]),
        "lon": float(results[0]["lon"]),
    }

    cache.set(cache_key, result, timeout=60 * 60 * 24 * 30)  # 30 days cache

    return result
