from math import radians, sin, cos, sqrt, atan2

def haversine_miles(lat1, lon1, lat2, lon2):
    """
    Calculate the great-circle distance between two points
    on the Earth in miles using the Haversine formula.
    """
    earth_radius_miles = 3958.8

    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)

    r_lat1 = radians(lat1)
    r_lat2 = radians(lat2)

    a = (
        sin(dlat / 2) ** 2
        + cos(r_lat1) * cos(r_lat2) * sin(dlon / 2) ** 2
    )

    c = 2 * atan2(sqrt(a), sqrt(1 - a))

    return earth_radius_miles * c
