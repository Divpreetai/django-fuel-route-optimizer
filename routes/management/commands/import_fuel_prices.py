import csv
import time
import requests
from django.core.management.base import BaseCommand
from routes.models import FuelStation

# List of Canadian provinces to skip
CANADIAN_STATES = {
    'AB', 'BC', 'MB', 'NB', 'NL', 'NS', 'NT', 'NU', 'ON', 'PE', 'QC', 'SK', 'YT'
}

class Command(BaseCommand):
    help = "Import fuel prices from CSV file and geocode locations"

    def add_arguments(self, parser):
        parser.add_argument("csv_path", type=str, help="Path to fuel prices CSV file")

    def handle(self, *args, **options):
        csv_path = options["csv_path"]

        self.stdout.write("Downloading US cities database for coordinate mapping...")
        us_cities_url = "https://raw.githubusercontent.com/kelvins/US-Cities-Database/main/csv/us_cities.csv"
        try:
            res = requests.get(us_cities_url, timeout=30)
            res.raise_for_status()
            city_lines = res.text.splitlines()
        except Exception as e:
            self.stderr.write(f"Failed to download US cities database: {e}")
            return

        # Map (city.lower(), state.upper()) -> (lat, lon)
        city_coords = {}
        reader = csv.DictReader(city_lines)
        for row in reader:
            key = (row["CITY"].strip().lower(), row["STATE_CODE"].strip().upper())
            city_coords[key] = (float(row["LATITUDE"]), float(row["LONGITUDE"]))

        self.stdout.write("Importing fuel prices from CSV...")
        
        stations_to_create = []
        created_count = 0
        skipped_canada = 0
        missing_coords = 0
        
        # Cache for Nominatim geocoding during import to avoid duplicate requests
        nominatim_cache = {}

        with open(csv_path, newline="", encoding="utf-8") as file:
            reader = csv.DictReader(file)
            
            for row in reader:
                city_raw = row.get("City", "").strip()
                state_raw = row.get("State", "").strip()
                
                if not city_raw or not state_raw:
                    continue
                
                state = state_raw.upper()
                city = city_raw.lower()
                
                # Skip Canadian stations
                if state in CANADIAN_STATES:
                    skipped_canada += 1
                    continue
                
                key = (city, state)
                lat, lon = None, None
                
                if key in city_coords:
                    lat, lon = city_coords[key]
                else:
                    # Fallback: Query Nominatim for the city & state (only US)
                    # Use a local cache to avoid duplicate calls for the same city
                    cache_key = f"{city_raw}, {state}"
                    if cache_key in nominatim_cache:
                        lat, lon = nominatim_cache[cache_key]
                    else:
                        self.stdout.write(f"City '{city_raw}, {state}' not in cities DB. Querying Nominatim...")
                        try:
                            # Respect Nominatim's usage policy (1 request/sec)
                            time.sleep(1.0)
                            headers = {"User-Agent": "fuel-route-optimizer-import-script"}
                            nom_res = requests.get(
                                "https://nominatim.openstreetmap.org/search",
                                params={"q": f"{city_raw}, {state}, US", "format": "json", "limit": 1},
                                headers=headers,
                                timeout=10
                            )
                            nom_res.raise_for_status()
                            data = nom_res.json()
                            if data:
                                lat = float(data[0]["lat"])
                                lon = float(data[0]["lon"])
                                nominatim_cache[cache_key] = (lat, lon)
                                self.stdout.write(f"Successfully geocoded '{city_raw}, {state}' to ({lat}, {lon})")
                            else:
                                nominatim_cache[cache_key] = (None, None)
                                self.stderr.write(f"Could not geocode '{city_raw}, {state}' via Nominatim")
                        except Exception as ex:
                            self.stderr.write(f"Error querying Nominatim for '{city_raw}, {state}': {ex}")
                            nominatim_cache[cache_key] = (None, None)
                
                if lat is not None and lon is not None:
                    # Price parsing
                    try:
                        price = float(row.get("Retail Price") or 0.0)
                    except ValueError:
                        price = 0.0
                        
                    stations_to_create.append(
                        FuelStation(
                            name=row.get("Truckstop Name", "").strip(),
                            address=row.get("Address", "").strip(),
                            city=city_raw,
                            state=state,
                            latitude=lat,
                            longitude=lon,
                            price_per_gallon=price
                        )
                    )
                    created_count += 1
                else:
                    missing_coords += 1

        self.stdout.write(f"Clearing existing fuel stations from database...")
        FuelStation.objects.all().delete()
        
        self.stdout.write(f"Saving {len(stations_to_create)} fuel stations in bulk...")
        FuelStation.objects.bulk_create(stations_to_create, batch_size=999)
        
        self.stdout.write(
            self.style.SUCCESS(
                f"Successfully completed: Imported {created_count} stations. "
                f"Skipped {skipped_canada} Canadian stations. "
                f"Skipped {missing_coords} stations due to missing coordinates."
            )
        )
