# Fuel Route Optimizer API

A Django REST API that calculates a driving route between two USA locations, identifies the most cost-effective fuel stops along the route based on vehicle constraints (500-mile range, 10 MPG), and estimates the total fuel cost.

## Features

- **USA Route Calculation**: Takes any start and finish location inside the US and resolves them using OpenStreetMap Nominatim.
- **Single-Call Routing**: Calls the OSRM Public Routing API once to fetch the complete route geometry (GeoJSON LineString).
- **Fast Corridor Search**: Uses a grid-based spatial index to match the 7,500+ fuel stations from the CSV to the nearest points on the route in O(N) time (under 10ms).
- **Greedy Optimization**: Recommends the cheapest feasible fuel stops along the route using a greedy search with backtracking/feasibility protection to ensure the vehicle never runs out of fuel.
- **Disk Caching**: Uses a file-based cache to persist geocoding and routing responses on disk, providing sub-50ms response times for repeating requests.

---

## Assumptions & Design Decisions

- **Starting Fuel**: The vehicle starts with a full tank of fuel (allowing it to travel up to 500 miles).
- **Fuel Efficiency**: The vehicle achieves a fixed fuel efficiency of 10 miles per gallon (MPG).
- **Approximate Coordinates**: Since the provided CSV file does not include exact coordinates for the fuel stations, they are mapped during import to the coordinates of their respective city and state. To compensate for this approximation and ensure we do not miss valid stops near highways, we search a wider corridor of **25 miles** (`ROUTE_CORRIDOR_MILES = 25`) around the route.
- **Greedy Refueling Heuristic**: At every refueling decision point, the optimizer checks stations reachable within the remaining range, filters stations near the route corridor, verifies that the next segment is feasible, and picks the cheapest feasible station. This greedy cost-effective strategy is used instead of a full graph-based global optimization.

---

## Tech Stack

- **Framework**: Django 5.1 / Django REST Framework
- **Database**: SQLite
- **Third-Party APIs**: OSRM (Open Source Routing Machine), OSM Nominatim
- **Data Handling**: Pandas, Requests

---

## Getting Started

### 1. Prerequisites
Ensure you have Python 3.11+ installed.

### 2. Setup Virtual Environment and Install Dependencies
```bash
# Create and activate virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install requirements
pip install -r requirements.txt
```

### 3. Apply Database Migrations
```bash
python manage.py migrate
```

### 4. Import Fuel Price Dataset
```bash
python manage.py import_fuel_prices fuel-prices-for-be-assessment.csv
```

### 5. Run the Server
```bash
python manage.py runserver
```

---

## API Usage

### Calculate Refueling Plan

- **Endpoint**: `POST /api/route/fuel-plan/`
- **Headers**: `Content-Type: application/json`
- **Request Body**:
  ```json
  {
    "start": "New York, NY",
    "finish": "Los Angeles, CA"
  }
  ```

- **Response Body**:
  ```json
  {
    "start": "New York, NY",
    "finish": "Los Angeles, CA",
    "total_distance_miles": 2798.19,
    "vehicle_range_miles": 500,
    "miles_per_gallon": 10,
    "total_gallons_needed": 279.82,
    "estimated_total_fuel_cost": 870.72,
    "route_map": {
      "type": "LineString",
      "coordinates": [
        [-74.006, 40.7128],
        [-74.015, 40.7153],
        ...
      ]
    },
    "fuel_stops": [
      {
        "name": "SHEETZ #639",
        "address": "123 Route St",
        "city": "Youngstown",
        "state": "OH",
        "latitude": 41.0986,
        "longitude": -80.6474,
        "price_per_gallon": 3.059,
        "distance_from_start_miles": 394.4,
        "gallons_filled": 39.44,
        "cost": 120.65
      },
      ...
    ]
  }
  ```

---

## Running Tests
Run the automated test suite:
```bash
python manage.py test
```
