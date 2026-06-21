from unittest.mock import patch
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from routes.models import FuelStation
from routes.services.distance_utils import haversine_miles
from routes.services.geocoding_service import geocode_location
from routes.services.routing_service import get_route
from routes.services.fuel_optimizer import optimize_fuel_stops

class DistanceUtilsTestCase(TestCase):
    def test_haversine_miles(self):
        # Distance between NY (40.7128, -74.0060) and LA (34.0522, -118.2437) is approx 2446 miles
        dist = haversine_miles(40.7128, -74.0060, 34.0522, -118.2437)
        self.assertTrue(2400 <= dist <= 2500)

        # Distance to itself should be 0
        self.assertEqual(haversine_miles(40.7128, -74.0060, 40.7128, -74.0060), 0.0)

class ServicesTestCase(TestCase):
    @patch('requests.get')
    def test_geocode_location_success(self, mock_get):
        mock_get.return_value.json.return_value = [{"lat": "40.7128", "lon": "-74.0060"}]
        mock_get.return_value.status_code = 200
        
        coords = geocode_location("New York, NY")
        self.assertEqual(coords, {"lat": 40.7128, "lon": -74.0060})

    @patch('requests.get')
    def test_geocode_location_not_found(self, mock_get):
        mock_get.return_value.json.return_value = []
        mock_get.return_value.status_code = 200
        
        with self.assertRaises(ValueError):
            geocode_location("Unknown Location")

    @patch('requests.get')
    def test_get_route_success(self, mock_get):
        mock_get.return_value.json.return_value = {
            "code": "Ok",
            "routes": [{
                "distance": 160934.4,  # 100 miles
                "duration": 7200,
                "geometry": {
                    "coordinates": [[-74.0060, 40.7128], [-75.1652, 39.9526]]
                }
            }]
        }
        mock_get.return_value.status_code = 200
        
        route = get_route({"lat": 40.7128, "lon": -74.0060}, {"lat": 39.9526, "lon": -75.1652})
        self.assertAlmostEqual(route["distance_miles"], 100.0, places=2)
        self.assertEqual(route["coordinates"], [[-74.0060, 40.7128], [-75.1652, 39.9526]])

class FuelOptimizerTestCase(TestCase):
    def setUp(self):
        # Clear database and seed test fuel stations along a route
        FuelStation.objects.all().delete()
        
        # We will design a simple straight line route along latitude 40.0, going from longitude -80.0 to -70.0.
        # Longitude distance at lat 40: 1 degree longitude ≈ 53.06 miles.
        # Total distance is approx 530.6 miles.
        # Station A: approx 212 miles from start (lon = -76.0), price 3.00
        # Station B: approx 318 miles from start (lon = -74.0), price 2.50
        # Station C: approx 424 miles from start (lon = -72.0), price 4.00
        
        self.station_a = FuelStation.objects.create(
            name="Cheap Station A",
            address="123 Route St",
            city="City A",
            state="PA",
            latitude=40.0,
            longitude=-76.0,
            price_per_gallon=3.00
        )
        self.station_b = FuelStation.objects.create(
            name="Super Cheap Station B",
            address="456 Route St",
            city="City B",
            state="NJ",
            latitude=40.0,
            longitude=-74.0,
            price_per_gallon=2.50
        )
        self.station_c = FuelStation.objects.create(
            name="Expensive Station C",
            address="789 Route St",
            city="City C",
            state="NY",
            latitude=40.0,
            longitude=-72.0,
            price_per_gallon=4.00
        )

    def test_optimize_fuel_stops(self):
        # Create coordinates for a straight line route from longitude -80.0 to -70.0 (approx 530.6 miles)
        route_coords = [
            [-80.0, 40.0],
            [-78.0, 40.0],
            [-76.0, 40.0],
            [-74.0, 40.0],
            [-72.0, 40.0],
            [-70.0, 40.0]
        ]
        
        plan = optimize_fuel_stops(route_coords, 530.6)
        
        # Vehicle starts with full tank (500 miles range).
        # Total distance is 530.6 miles, which is > 500, so we must stop once.
        # Search range from 0.0 is [0.0, 500.0].
        # Feasible stations: A (212m) and B (318m). Station C (424m) is also feasible.
        # Cheapest station is Station B ($2.50).
        # The optimizer should select Station B because it is the cheapest in the search window.
        self.assertEqual(len(plan["fuel_stops"]), 1)
        self.assertEqual(plan["fuel_stops"][0]["name"], "Super Cheap Station B")
        self.assertEqual(plan["fuel_stops"][0]["price_per_gallon"], 2.50)

class FuelPlanAPITestCase(APITestCase):
    @patch('routes.views.geocode_location')
    @patch('routes.views.get_route')
    def test_fuel_plan_api(self, mock_get_route, mock_geocode):
        # Set up geocoding and routing mocks
        mock_geocode.side_effect = [
            {"lat": 40.7128, "lon": -74.0060}, # start
            {"lat": 39.9526, "lon": -75.1652}  # finish
        ]
        mock_get_route.return_value = {
            "distance_miles": 100.0,
            "duration_seconds": 7200,
            "coordinates": [[-74.0060, 40.7128], [-75.1652, 39.9526]]
        }
        
        # Create a nearby station in DB
        FuelStation.objects.create(
            name="API Test Station",
            address="API Road",
            city="API City",
            state="NY",
            latitude=40.3,
            longitude=-74.5,
            price_per_gallon=3.25
        )
        
        url = reverse('fuel-plan')
        data = {
            "start": "New York, NY",
            "finish": "Philadelphia, PA"
        }
        
        response = self.client.post(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["start"], "New York, NY")
        self.assertEqual(response.data["finish"], "Philadelphia, PA")
        self.assertEqual(response.data["total_distance_miles"], 100.0)
        self.assertEqual(response.data["miles_per_gallon"], 10)
        self.assertEqual(response.data["vehicle_range_miles"], 500)
        self.assertIn("route_map", response.data)
        self.assertIn("fuel_stops", response.data)
