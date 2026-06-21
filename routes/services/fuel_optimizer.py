from collections import defaultdict
from .distance_utils import haversine_miles
from routes.models import FuelStation

VEHICLE_RANGE_MILES = 500
MILES_PER_GALLON = 10
ROUTE_CORRIDOR_MILES = 25

def optimize_fuel_stops(route_coordinates, total_distance_miles):
    """
    Find optimal fuel stops along the route.
    route_coordinates: list of [lon, lat] points
    total_distance_miles: total distance of the route
    """
    route_points = build_route_points_with_distance(route_coordinates)

    # Find nearby fuel stations using the grid spatial index
    candidates = find_nearby_fuel_stations(route_points)

    selected_stops = []
    current_distance = 0.0

    # Sort candidates by distance from start
    candidates.sort(key=lambda x: x["distance_from_start"])

    while total_distance_miles - current_distance > VEHICLE_RANGE_MILES:
        # Define ranges to search for candidates:
        # 1. Prefer stations further out (250-500 miles away) to minimize stops
        # 2. Fallback to closer stations if none found further out
        search_windows = [
            (current_distance + 250, current_distance + VEHICLE_RANGE_MILES),
            (current_distance + 100, current_distance + VEHICLE_RANGE_MILES),
            (current_distance, current_distance + VEHICLE_RANGE_MILES)
        ]

        reachable_candidates = []
        for min_d, max_d in search_windows:
            reachable_candidates = [
                c for c in candidates
                if min_d <= c["distance_from_start"] <= max_d
            ]
            if reachable_candidates:
                break

        # Filter candidates that are feasible (i.e. can reach next stations or destination)
        feasible_candidates = [
            c for c in reachable_candidates
            if is_station_feasible(c, candidates, total_distance_miles)
        ]

        if not feasible_candidates:
            # If no feasible candidate in preferred windows, try the full reachable range
            all_reachable = [
                c for c in candidates
                if current_distance < c["distance_from_start"] <= current_distance + VEHICLE_RANGE_MILES
            ]
            feasible_candidates = [
                c for c in all_reachable
                if is_station_feasible(c, candidates, total_distance_miles)
            ]

        if not feasible_candidates:
            raise ValueError(
                f"No feasible fuel station found within vehicle range of {VEHICLE_RANGE_MILES} miles "
                f"from current distance {current_distance:.2f} miles."
            )

        # Choose the cheapest feasible station
        cheapest_candidate = min(
            feasible_candidates,
            key=lambda item: item["station"].price_per_gallon,
        )

        station = cheapest_candidate["station"]
        station_distance = cheapest_candidate["distance_from_start"]

        selected_stops.append(
            {
                "name": station.name,
                "address": station.address,
                "city": station.city,
                "state": station.state,
                "latitude": station.latitude,
                "longitude": station.longitude,
                "price_per_gallon": station.price_per_gallon,
                "distance_from_start_miles": round(station_distance, 2),
                "_distance_from_start": station_distance,
            }
        )

        current_distance = station_distance

    total_cost, starting_price = price_route_segments(
        selected_stops,
        route_points[0],
        total_distance_miles,
    )

    for stop in selected_stops:
        stop.pop("_distance_from_start", None)

    return {
        "fuel_stops": selected_stops,
        "total_cost": total_cost,
        "starting_fuel_price": starting_price,
    }

def price_route_segments(selected_stops, start_point, total_distance_miles):
    """
    Price each route leg by the fuel source for that leg: the first leg uses
    a local starting estimate, then each selected stop fuels the next leg.
    """
    starting_price = estimate_starting_fuel_price(start_point)
    total_cost = 0.0
    previous_distance = 0.0
    previous_price = starting_price

    for index, stop in enumerate(selected_stops):
        stop_distance = stop["_distance_from_start"]
        previous_leg_miles = stop_distance - previous_distance
        total_cost += (previous_leg_miles / MILES_PER_GALLON) * previous_price

        next_distance = (
            selected_stops[index + 1]["_distance_from_start"]
            if index + 1 < len(selected_stops)
            else total_distance_miles
        )
        next_leg_miles = next_distance - stop_distance
        gallons = next_leg_miles / MILES_PER_GALLON
        cost = gallons * stop["price_per_gallon"]

        stop["gallons_filled"] = round(gallons, 2)
        stop["cost"] = round(cost, 2)

        previous_distance = stop_distance
        previous_price = stop["price_per_gallon"]

    final_leg_miles = total_distance_miles - previous_distance
    total_cost += (final_leg_miles / MILES_PER_GALLON) * previous_price

    return total_cost, starting_price

def build_route_points_with_distance(route_coordinates):
    """
    Convert raw coordinates to points and pre-calculate cumulative mileage.
    """
    points = []
    cumulative_distance = 0.0
    previous = None

    for lon, lat in route_coordinates:
        if previous:
            cumulative_distance += haversine_miles(
                previous["lat"],
                previous["lon"],
                lat,
                lon,
            )

        points.append(
            {
                "lat": lat,
                "lon": lon,
                "distance_from_start": cumulative_distance,
            }
        )
        previous = {"lat": lat, "lon": lon}

    return points

def find_nearby_fuel_stations(route_points):
    """
    Find fuel stations close to the route using grid-based spatial indexing.
    O(N) search where N is the number of stations in the database.
    """
    # 1. Build a spatial grid of route points
    grid_size = 0.15  # approx 10 miles
    grid = defaultdict(list)
    
    for pt in route_points:
        cell = (int(pt["lat"] / grid_size), int(pt["lon"] / grid_size))
        grid[cell].append(pt)

    # 2. Get bounding box for the entire route
    lats = [p["lat"] for p in route_points]
    lons = [p["lon"] for p in route_points]
    
    # Query database for stations in bounding box (with buffer)
    stations = FuelStation.objects.filter(
        latitude__gte=min(lats) - 0.3,
        latitude__lte=max(lats) + 0.3,
        longitude__gte=min(lons) - 0.3,
        longitude__lte=max(lons) + 0.3,
    )

    candidates = []
    
    # 3. Use grid to find stations near the route points
    for station in stations:
        s_cell_lat = int(station.latitude / grid_size)
        s_cell_lon = int(station.longitude / grid_size)
        
        # Check current and 8 neighboring grid cells
        nearby_route_points = []
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                cell = (s_cell_lat + i, s_cell_lon + j)
                if cell in grid:
                    nearby_route_points.extend(grid[cell])
        
        if not nearby_route_points:
            continue

        # Find closest route point among the nearby route points
        nearest_point = None
        nearest_distance = float("inf")
        
        # Sample points to make it faster if there are many in nearby cells
        for point in nearby_route_points:
            dist = haversine_miles(
                station.latitude,
                station.longitude,
                point["lat"],
                point["lon"]
            )
            if dist < nearest_distance:
                nearest_distance = dist
                nearest_point = point
                
        if nearest_distance <= ROUTE_CORRIDOR_MILES:
            candidates.append({
                "station": station,
                "distance_from_start": nearest_point["distance_from_start"],
                "corridor_distance": nearest_distance
            })
            
    return candidates

def is_station_feasible(station, all_stations, total_distance_miles):
    """
    Check if a station is feasible, meaning the vehicle can either reach
    the destination from here, or reach at least one other station.
    """
    d = station["distance_from_start"]
    if total_distance_miles - d <= VEHICLE_RANGE_MILES:
        return True
    
    for s in all_stations:
        if d < s["distance_from_start"] <= d + VEHICLE_RANGE_MILES:
            return True
            
    return False

def estimate_starting_fuel_price(start_point):
    """
    Estimate starting fuel price by finding the closest fuel station in DB.
    """
    stations = FuelStation.objects.all()
    if not stations.exists():
        return 3.50  # Default fallback if DB is empty
        
    closest_station = min(
        stations,
        key=lambda s: haversine_miles(
            s.latitude,
            s.longitude,
            start_point["lat"],
            start_point["lon"],
        ),
    )
    return closest_station.price_per_gallon
