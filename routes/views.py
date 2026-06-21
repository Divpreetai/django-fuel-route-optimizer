from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status

from .services.geocoding_service import geocode_location
from .services.routing_service import get_route
from .services.fuel_optimizer import optimize_fuel_stops

class FuelPlanAPIView(APIView):
    """
    POST API that takes start and finish locations, calculates the route,
    and returns a list of cost-effective fuel stops and total cost.
    """
    def get(self, request):
        return Response({
            "message": "Welcome to the Fuel Route Optimizer API",
            "instruction": "Please send a POST request to this endpoint with your start and finish locations.",
            "method": "POST",
            "payload_example": {
                "start": "New York, NY",
                "finish": "Los Angeles, CA"
            }
        })

    def post(self, request):
        start = request.data.get("start")
        finish = request.data.get("finish")

        if not start or not finish:
            return Response(
                {"error": "Both start and finish locations are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            # 1. Geocode start and finish
            start_coords = geocode_location(start)
            finish_coords = geocode_location(finish)

            # 2. Get route coordinates and distance (miles)
            route = get_route(start_coords, finish_coords)

            # 3. Optimize fuel stops based on fuel price database
            fuel_plan = optimize_fuel_stops(
                route_coordinates=route["coordinates"],
                total_distance_miles=route["distance_miles"],
            )

            # 4. Return results
            return Response(
                {
                    "start": start,
                    "finish": finish,
                    "total_distance_miles": round(route["distance_miles"], 2),
                    "vehicle_range_miles": 500,
                    "miles_per_gallon": 10,
                    "total_gallons_needed": round(route["distance_miles"] / 10, 2),
                    "starting_fuel_price_per_gallon": round(
                        fuel_plan["starting_fuel_price"], 3
                    ),
                    "estimated_total_fuel_cost": round(
                        fuel_plan["total_cost"], 2
                    ),
                    "route_map": {
                        "type": "LineString",
                        "coordinates": route["coordinates"],
                    },
                    "fuel_stops": fuel_plan["fuel_stops"],
                }
            )

        except ValueError as val_err:
            return Response(
                {"error": str(val_err)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as exc:
            return Response(
                {"error": f"An error occurred: {str(exc)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

from django.http import JsonResponse

def api_root(request):
    return JsonResponse({
        "message": "Welcome to the Fuel Route Optimizer API",
        "status": "operational",
        "endpoints": {
            "fuel_plan": {
                "path": "/api/route/fuel-plan/",
                "method": "POST",
                "payload_example": {
                    "start": "New York, NY",
                    "finish": "Los Angeles, CA"
                }
            }
        }
    })
