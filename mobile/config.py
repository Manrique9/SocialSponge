"""Runtime configuration. Override with environment variables when running locally:

    SC_API_URL=http://192.168.1.20:8000 flet run            # real phone on your Wi-Fi
    SC_DEV_LOCATION=33.2148,-97.1331 flet run              # fake GPS (simulators / desktop)
"""
import os

# Set this to your hosted backend before building release binaries.
PROD_API_URL = "https://api.example.com"
DEBUG = os.getenv("SC_DEBUG", "1") == "1"
APP_VERSION = "0.1.0"
SHARE_BASE_URL = "https://socialsponge.app/e"  # web landing page / deep link for shared events
SUPPORT_EMAIL = "support@socialsponge.app"
TERMS_URL = "https://socialsponge.app/terms"
PRIVACY_URL = "https://socialsponge.app/privacy"
# OpenStreetMap's public tile server is for light use only: swap for MapTiler / Stadia / Mapbox in production.
MAP_TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
MAP_USER_AGENT = "app.socialsponge.mobile"
DEFAULT_CENTER = (33.2148, -97.1331)  # used by the map until we know where the user is
LANGUAGES = {"en": "English", "es": "Español", "fr": "Français"}
NEAR_RADIUS_KM = 10


def api_url(platform_name: str = "") -> str:
    if os.getenv("SC_API_URL"):
        return os.environ["SC_API_URL"].rstrip("/")
    if not DEBUG:
        return PROD_API_URL
    # The Android emulator reaches the host machine at 10.0.2.2; iOS simulator / desktop use localhost.
    if "android" in platform_name.lower():
        return "http://10.0.2.2:8000"
    return "http://127.0.0.1:8000"


def dev_location() -> tuple[float, float] | None:
    raw = os.getenv("SC_DEV_LOCATION")
    if not raw:
        return None
    coordinates = raw.split(",")
    lat, lng = (float(x) for x in coordinates)
    return lat, lng


SERVICE_FEE_CENTS = 99  # mirrors the backend default; the order response is the source of truth
