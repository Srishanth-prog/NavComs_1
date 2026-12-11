"""All settings in one place."""

# External map services (free, public, for light demo use only). Change here to switch provider.
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OSRM_URL = "https://router.project-osrm.org/route/v1/driving"
OVERPASS_URLS = [  # tried in order until one answers
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
USER_AGENT = "NavComs-college-project/1.0"

ALERT_CODES = {
    "1ACC": "Accident",
    "2TRF": "Traffic congestion",
    "3BLK": "Road blockage",
    "4HLP": "Request for help",
}
ALERT_LIFETIME_HOURS = 6
SHARE_LIFETIME_MINUTES = 60
ROUTE_MATCH_KM = 10        # start AND end must both be this close to share a chat room
NEARBY_RADIUS_M = 5000
NEARBY_WIDE_RADIUS_M = 20000  # used if nothing is found close by
ALONG_ROUTE_RADIUS_M = 1000

DEMO_ACCOUNTS = [
    ("Admin", "admin@navcoms.local", "Admin@123", "admin"),
    ("Demo Student", "student@navcoms.local", "Student@123", "user"),
]
