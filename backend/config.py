"""Application configuration and constants for Twiggy Genie."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = Path(os.environ.get("DATA_DIR", BASE_DIR / "data"))
FRONTEND_DIR = BASE_DIR / "frontend"
DB_PATH = Path(os.environ.get("DB_PATH", BASE_DIR / "twiggy_genie.db"))

# Security settings
_env_secret = os.environ.get("SECRET_KEY", "").strip()
if os.getenv("APP_ENV") == "production" and len(_env_secret) < 32:
    raise RuntimeError("Set a strong SECRET_KEY of 32 or more characters for production.")
SECRET_KEY: str = _env_secret if _env_secret else secrets.token_urlsafe(48)
SECRET_KEY_IS_EPHEMERAL: bool = not bool(_env_secret)
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_HOURS = int(os.environ.get("JWT_EXPIRE_HOURS", "24"))
CONFIRMATION_TTL_SECONDS = int(os.environ.get("CONFIRMATION_TTL_SECONDS", "600"))

# Commerce settings
HIGH_VALUE_THRESHOLD = float(os.environ.get("HIGH_VALUE_THRESHOLD", "2000"))
FREE_DELIVERY_THRESHOLD = float(os.environ.get("FREE_DELIVERY_THRESHOLD", "250"))
DELIVERY_FEE_INR = float(os.environ.get("DELIVERY_FEE_INR", "25"))
GST_RATE = float(os.environ.get("GST_RATE", "0.05"))
MAX_ITEM_QUANTITY = 50
# Seconds between simulated order lifecycle stages (PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED)
ORDER_STEP_SECONDS = int(os.environ.get("ORDER_STEP_SECONDS", "12"))

# LLM / Genie settings
GEMINI_API_KEY = (
    os.environ.get("GEMINI_API_KEY", "").strip()
    or os.environ.get("GOOGLE_API_KEY", "").strip()
)
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")

# Optional PostgreSQL URL placeholder for Render deployment docs (SQLite default works out of the box)
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()

# Server / CORS settings
APP_BASE_URL = os.environ.get("APP_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
ALLOWED_ORIGINS = [
    o.strip()
    for o in os.environ.get("ALLOWED_ORIGINS", "").split(",")
    if o.strip()
]

# Extension catalogue toggle (keep 0 in competition eval runner to preserve core-only benchmark)
ENABLE_EXTENSION_DATASET = os.environ.get("ENABLE_EXTENSION_DATASET", "1").strip().lower() not in (
    "0",
    "false",
    "no",
)
EXTENSION_DATA_DIR = Path(os.environ.get("EXTENSION_DATA_DIR", DATA_DIR / "extension"))

# Default coordinates for each supported city (core 6 + 7 Telangana & Andhra Pradesh extension cities)
CITY_COORDINATES: dict[str, tuple[float, float]] = {
    "Hyderabad": (17.3892, 78.4804),
    "Warangal": (17.9689, 79.5941),
    "Kollapur": (16.1100, 78.3167),
    "Vijayawada": (16.5062, 80.6480),
    "Guntur": (16.3067, 80.4365),
    "Visakhapatnam": (17.6868, 83.2185),
    "Tirupati": (13.6288, 79.4192),
    "Kurnool": (15.8281, 78.0373),
    "Bengaluru": (12.9680, 77.5871),
    "Chennai": (13.0689, 80.2747),
    "Mumbai": (19.0590, 72.8782),
    "Delhi": (28.6225, 77.2146),
    "Pune": (18.5116, 73.8745),
}

CITY_STATES: dict[str, str] = {
    "Hyderabad": "Telangana",
    "Warangal": "Telangana",
    "Kollapur": "Telangana",
    "Vijayawada": "Andhra Pradesh",
    "Guntur": "Andhra Pradesh",
    "Visakhapatnam": "Andhra Pradesh",
    "Tirupati": "Andhra Pradesh",
    "Kurnool": "Andhra Pradesh",
    "Bengaluru": "Karnataka",
    "Chennai": "Tamil Nadu",
    "Mumbai": "Maharashtra",
    "Delhi": "Delhi NCR",
    "Pune": "Maharashtra",
}

CORE_DATASET_CITIES: tuple[str, ...] = (
    "Bengaluru",
    "Chennai",
    "Delhi",
    "Hyderabad",
    "Mumbai",
    "Pune",
)

CITY_DEFAULT_ADDRESSES: dict[str, str] = {
    "Hyderabad": "22 Jubilee Hills Road 36, Hyderabad - 500033",
    "Warangal": "14 Nakkalagutta Main Road, Hanamkonda, Warangal - 506001",
    "Kollapur": "7 Bus Stand Road, Kollapur Town, Kollapur - 509102",
    "Vijayawada": "42 Benz Circle, MG Road, Vijayawada - 520010",
    "Guntur": "19 Brodipet 4th Line, Guntur - 522002",
    "Visakhapatnam": "11 MVP Colony Double Road, Visakhapatnam - 530017",
    "Tirupati": "28 Air Bypass Road, Korlagunta, Tirupati - 517501",
    "Kurnool": "9 Raj Vihar Circle, Kurnool - 518001",
    "Bengaluru": "12 MG Road, Indiranagar, Bengaluru - 560038",
    "Chennai": "45 Anna Salai, T. Nagar, Chennai - 600017",
    "Mumbai": "88 Linking Road, Bandra West, Mumbai - 400050",
    "Delhi": "18 Connaught Place, New Delhi - 110001",
    "Pune": "14 FC Road, Shivajinagar, Pune - 411004",
}

# Optional external reverse geocoding endpoint (e.g., https://nominatim.openstreetmap.org/reverse)
REVERSE_GEOCODE_URL = os.environ.get("REVERSE_GEOCODE_URL", "").strip()
REVERSE_GEOCODE_TIMEOUT_SECONDS = float(os.environ.get("REVERSE_GEOCODE_TIMEOUT_SECONDS", "4.0"))
CITY_METRO_RADIUS_KM = float(os.environ.get("CITY_METRO_RADIUS_KM", "60"))

# Per-city radius override for smaller towns (default CITY_METRO_RADIUS_KM)
CITY_RADIUS_OVERRIDES_KM: dict[str, float] = {
    "Kollapur": 40.0,
    "Warangal": 45.0,
    "Guntur": 40.0,
    "Tirupati": 45.0,
    "Kurnool": 45.0,
}

# Curated neighborhood, street & PIN code suggestions across all 13 supported cities
CITY_LOCALITIES: dict[str, list[dict[str, object]]] = {
    "Hyderabad": [
        {"area": "Jubilee Hills", "address": "22 Jubilee Hills Road 36, Hyderabad - 500033", "pincode": "500033", "lat": 17.4319, "lng": 78.4073},
        {"area": "Banjara Hills", "address": "Road No. 12, Banjara Hills, Hyderabad - 500034", "pincode": "500034", "lat": 17.4156, "lng": 78.4347},
        {"area": "HITEC City", "address": "Cyber Towers, HITEC City, Hyderabad - 500081", "pincode": "500081", "lat": 17.4483, "lng": 78.3915},
        {"area": "Gachibowli", "address": "Financial District Road, Gachibowli, Hyderabad - 500032", "pincode": "500032", "lat": 17.4401, "lng": 78.3489},
        {"area": "Madhapur", "address": "Ayyappa Society Main Road, Madhapur, Hyderabad - 500081", "pincode": "500081", "lat": 17.4486, "lng": 78.3908},
        {"area": "Secunderabad", "address": "SD Road, Clock Tower, Secunderabad, Hyderabad - 500003", "pincode": "500003", "lat": 17.4399, "lng": 78.4983},
        {"area": "Begumpet", "address": "SP Road, Prakash Nagar, Begumpet, Hyderabad - 500016", "pincode": "500016", "lat": 17.4447, "lng": 78.4622},
    ],
    "Warangal": [
        {"area": "Hanamkonda", "address": "14 Nakkalagutta Main Road, Hanamkonda, Warangal - 506001", "pincode": "506001", "lat": 18.0001, "lng": 79.5582},
        {"area": "Kazipet", "address": "Station Road, Fatimanagar, Kazipet, Warangal - 506003", "pincode": "506003", "lat": 17.9776, "lng": 79.5126},
        {"area": "Subedari", "address": "Collectorate Road, Subedari, Warangal - 506001", "pincode": "506001", "lat": 17.9912, "lng": 79.5529},
        {"area": "Nakkalagutta", "address": "Nayeem Nagar Cross, Nakkalagutta, Warangal - 506001", "pincode": "506001", "lat": 18.0054, "lng": 79.5665},
        {"area": "Warangal Station Road", "address": "Mandi Bazaar Road, Warangal - 506002", "pincode": "506002", "lat": 17.9682, "lng": 79.5994},
    ],
    "Kollapur": [
        {"area": "Kollapur Town", "address": "Main Bazaar Street, Kollapur Town, Kollapur - 509102", "pincode": "509102", "lat": 16.1086, "lng": 78.3168},
        {"area": "Bus Stand Road", "address": "7 Bus Stand Road, Kollapur - 509102", "pincode": "509102", "lat": 16.1112, "lng": 78.3195},
        {"area": "Somasila Road", "address": "Somasila Highway Cross, Kollapur - 509102", "pincode": "509102", "lat": 16.1014, "lng": 78.3210},
        {"area": "Singotam Road", "address": "Singotam Temple Road, Kollapur - 509102", "pincode": "509102", "lat": 16.1155, "lng": 78.3121},
    ],
    "Vijayawada": [
        {"area": "Benz Circle", "address": "42 Benz Circle, MG Road, Vijayawada - 520010", "pincode": "520010", "lat": 16.5008, "lng": 80.6531},
        {"area": "MG Road Labbipet", "address": "Bandar Road, Labbipet, Vijayawada - 520010", "pincode": "520010", "lat": 16.5050, "lng": 80.6409},
        {"area": "Governorpet", "address": "Eluru Road, Governorpet, Vijayawada - 520002", "pincode": "520002", "lat": 16.5122, "lng": 80.6299},
        {"area": "Patamata", "address": "Autonagar Main Road, Patamata, Vijayawada - 520010", "pincode": "520010", "lat": 16.4932, "lng": 80.6654},
        {"area": "Bhavanipuram", "address": "HB Colony Main Road, Bhavanipuram, Vijayawada - 520012", "pincode": "520012", "lat": 16.5284, "lng": 80.5877},
    ],
    "Guntur": [
        {"area": "Brodipet", "address": "19 Brodipet 4th Line, Guntur - 522002", "pincode": "522002", "lat": 16.3069, "lng": 80.4317},
        {"area": "Arundelpeta", "address": "Arundelpeta 2nd Lane, Guntur - 522002", "pincode": "522002", "lat": 16.3031, "lng": 80.4404},
        {"area": "Lakshmipuram", "address": "Lakshmipuram Main Road, Guntur - 522007", "pincode": "522007", "lat": 16.3145, "lng": 80.4271},
        {"area": "Pattabhipuram", "address": "Pattabhipuram High School Road, Guntur - 522006", "pincode": "522006", "lat": 16.3188, "lng": 80.4422},
    ],
    "Visakhapatnam": [
        {"area": "MVP Colony", "address": "11 MVP Colony Double Road, Visakhapatnam - 530017", "pincode": "530017", "lat": 17.7410, "lng": 83.3374},
        {"area": "Siripuram", "address": "VIP Road, Siripuram Junction, Visakhapatnam - 530003", "pincode": "530003", "lat": 17.7219, "lng": 83.3187},
        {"area": "Dwaraka Nagar", "address": "Dwaraka Nagar 1st Lane, Visakhapatnam - 530016", "pincode": "530016", "lat": 17.7279, "lng": 83.3055},
        {"area": "Beach Road", "address": "RK Beach Road, Pandurangapuram, Visakhapatnam - 530002", "pincode": "530002", "lat": 17.7143, "lng": 83.3236},
        {"area": "Madhurawada", "address": "NH16 Main Road, Madhurawada, Visakhapatnam - 530048", "pincode": "530048", "lat": 17.8108, "lng": 83.3569},
    ],
    "Tirupati": [
        {"area": "Korlagunta", "address": "28 Air Bypass Road, Korlagunta, Tirupati - 517501", "pincode": "517501", "lat": 13.6267, "lng": 79.4234},
        {"area": "Tirumala Bypass", "address": "Leela Mahal Circle, Tirumala Bypass, Tirupati - 517501", "pincode": "517501", "lat": 13.6421, "lng": 79.4240},
        {"area": "Air Bypass Road", "address": "MR Palli Circle, Air Bypass Road, Tirupati - 517502", "pincode": "517502", "lat": 13.6195, "lng": 79.4092},
        {"area": "Alipiri Road", "address": "Kapila Theertham Cross, Alipiri Road, Tirupati - 517507", "pincode": "517507", "lat": 13.6512, "lng": 79.4170},
    ],
    "Kurnool": [
        {"area": "Raj Vihar", "address": "9 Raj Vihar Circle, Kurnool - 518001", "pincode": "518001", "lat": 15.8304, "lng": 78.0376},
        {"area": "C Camp", "address": "C Camp Main Road, Kurnool - 518002", "pincode": "518002", "lat": 15.8168, "lng": 78.0462},
        {"area": "Kallur Estate", "address": "Kallur Estate Road, Kurnool - 518003", "pincode": "518003", "lat": 15.8390, "lng": 78.0188},
        {"area": "Nandyal Road", "address": "Nandyal Checkpost Road, Kurnool - 518002", "pincode": "518002", "lat": 15.8091, "lng": 78.0593},
    ],
    "Bengaluru": [
        {"area": "Indiranagar", "address": "100 Feet Road, Indiranagar, Bengaluru - 560038", "pincode": "560038", "lat": 12.9719, "lng": 77.6412},
        {"area": "Koramangala", "address": "80 Feet Road, Koramangala 4th Block, Bengaluru - 560034", "pincode": "560034", "lat": 12.9352, "lng": 77.6245},
        {"area": "MG Road", "address": "12 MG Road, Shanthala Nagar, Bengaluru - 560001", "pincode": "560001", "lat": 12.9756, "lng": 77.6066},
        {"area": "Jayanagar", "address": "11th Main Road, Jayanagar 4th Block, Bengaluru - 560011", "pincode": "560011", "lat": 12.9299, "lng": 77.5838},
        {"area": "Whitefield", "address": "ITPL Main Road, Whitefield, Bengaluru - 560066", "pincode": "560066", "lat": 12.9698, "lng": 77.7499},
    ],
    "Mumbai": [
        {"area": "Bandra West", "address": "88 Linking Road, Bandra West, Mumbai - 400050", "pincode": "400050", "lat": 19.0607, "lng": 72.8362},
        {"area": "Andheri West", "address": "Veera Desai Road, Andheri West, Mumbai - 400053", "pincode": "400053", "lat": 19.1364, "lng": 72.8296},
        {"area": "Powai", "address": "Hiranandani Gardens, Powai, Mumbai - 400076", "pincode": "400076", "lat": 19.1197, "lng": 72.9051},
        {"area": "Lower Parel", "address": "Senapati Bapat Marg, Lower Parel, Mumbai - 400013", "pincode": "400013", "lat": 18.9977, "lng": 72.8376},
        {"area": "Colaba", "address": "Colaba Causeway, Colaba, Mumbai - 400005", "pincode": "400005", "lat": 18.9067, "lng": 72.8147},
    ],
    "Delhi": [
        {"area": "Connaught Place", "address": "18 Connaught Place, New Delhi - 110001", "pincode": "110001", "lat": 28.6315, "lng": 77.2167},
        {"area": "Hauz Khas", "address": "Hauz Khas Village, South Delhi, Delhi - 110016", "pincode": "110016", "lat": 28.5494, "lng": 77.2001},
        {"area": "Saket", "address": "Press Enclave Marg, Saket, New Delhi - 110017", "pincode": "110017", "lat": 28.5245, "lng": 77.2066},
        {"area": "Karol Bagh", "address": "Ajmal Khan Road, Karol Bagh, Delhi - 110005", "pincode": "110005", "lat": 28.6519, "lng": 77.1909},
        {"area": "Dwarka", "address": "Sector 12 Market, Dwarka, New Delhi - 110075", "pincode": "110075", "lat": 28.5921, "lng": 77.0460},
    ],
    "Chennai": [
        {"area": "T. Nagar", "address": "45 Anna Salai, T. Nagar, Chennai - 600017", "pincode": "600017", "lat": 13.0418, "lng": 80.2341},
        {"area": "Adyar", "address": "LB Road, Adyar, Chennai - 600020", "pincode": "600020", "lat": 13.0012, "lng": 80.2565},
        {"area": "Velachery", "address": "100 Feet Bypass Road, Velachery, Chennai - 600042", "pincode": "600042", "lat": 12.9815, "lng": 80.2180},
        {"area": "Anna Nagar", "address": "2nd Avenue, Anna Nagar, Chennai - 600040", "pincode": "600040", "lat": 13.0850, "lng": 80.2101},
        {"area": "Mylapore", "address": "Luz Church Road, Mylapore, Chennai - 600004", "pincode": "600004", "lat": 13.0339, "lng": 80.2619},
    ],
    "Pune": [
        {"area": "Shivajinagar", "address": "14 FC Road, Shivajinagar, Pune - 411004", "pincode": "411004", "lat": 18.5308, "lng": 73.8475},
        {"area": "Koregaon Park", "address": "North Main Road, Koregaon Park, Pune - 411001", "pincode": "411001", "lat": 18.5362, "lng": 73.8940},
        {"area": "Baner", "address": "Baner High Street, Baner, Pune - 411045", "pincode": "411045", "lat": 18.5590, "lng": 73.7868},
        {"area": "Viman Nagar", "address": "Symbiosis Road, Viman Nagar, Pune - 411014", "pincode": "411014", "lat": 18.5679, "lng": 73.9143},
        {"area": "Kothrud", "address": "Karve Road, Kothrud, Pune - 411038", "pincode": "411038", "lat": 18.5074, "lng": 73.8077},
    ],
}

CITY_ALIASES: dict[str, str] = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "chennai": "Chennai",
    "madras": "Chennai",
    "delhi": "Delhi",
    "new delhi": "Delhi",
    "ncr": "Delhi",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
    "secunderabad": "Hyderabad",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "pune": "Pune",
    "warangal": "Warangal",
    "hanamkonda": "Warangal",
    "kazipet": "Warangal",
    "wgl": "Warangal",
    "kollapur": "Kollapur",
    "vijayawada": "Vijayawada",
    "bezawada": "Vijayawada",
    "vja": "Vijayawada",
    "guntur": "Guntur",
    "visakhapatnam": "Visakhapatnam",
    "vizag": "Visakhapatnam",
    "visakha": "Visakhapatnam",
    "vtz": "Visakhapatnam",
    "tirupati": "Tirupati",
    "tirupathi": "Tirupati",
    "kurnool": "Kurnool",
}

SUPPORTED_DIETS = ("veg", "jain", "eggetarian", "nonveg")
SUPPORTED_ALLERGENS = (
    "dairy",
    "egg",
    "gluten",
    "peanut",
    "shellfish",
    "soy",
    "tree_nut",
)
ORDER_STATUSES = (
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
)

# Token pricing estimate for Gemini 2.5 Flash (USD per 1M tokens) for honest M6 cost tracking
GEMINI_INPUT_USD_PER_M = float(os.environ.get("GEMINI_INPUT_USD_PER_M", "0.30"))
GEMINI_OUTPUT_USD_PER_M = float(os.environ.get("GEMINI_OUTPUT_USD_PER_M", "2.50"))
