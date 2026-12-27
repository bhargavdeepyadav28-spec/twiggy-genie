"""Generate a deterministic separate extension catalogue for Twiggy Genie.

Preserves the original core competition dataset (data/restaurants.json, data/dishes.json,
data/intents.json) byte-for-byte unchanged. Writes strictly to data/extension/.

Includes:
- 28 food categories with realistic dishes, prices, spice levels, dietary tags, allergens, and prep times
- 7 new Telangana & Andhra Pradesh cities (Warangal, Kollapur, Vijayawada, Guntur, Visakhapatnam, Tirupati, Kurnool)
- Additional category-expanding kitchens across the 6 original cities (Hyderabad, Bengaluru, Chennai, Mumbai, Delhi, Pune)
- Prefixed IDs (EXT-R001+, EXT-D0001+) and explicit simulated metadata (is_simulated: true)
- Zero prompt injections
"""

from __future__ import annotations

import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "data" / "extension"

# 13 supported cities with centroid coords and state label
CITY_SPECS: dict[str, tuple[float, float, str, bool]] = {
    # city: (lat, lng, state, is_new_city)
    "Warangal": (17.9689, 79.5941, "Telangana", True),
    "Kollapur": (16.1100, 78.3167, "Telangana", True),
    "Vijayawada": (16.5062, 80.6480, "Andhra Pradesh", True),
    "Guntur": (16.3067, 80.4365, "Andhra Pradesh", True),
    "Visakhapatnam": (17.6868, 83.2185, "Andhra Pradesh", True),
    "Tirupati": (13.6288, 79.4192, "Andhra Pradesh", True),
    "Kurnool": (15.8281, 78.0373, "Andhra Pradesh", True),
    "Hyderabad": (17.3892, 78.4804, "Telangana", False),
    "Bengaluru": (12.9680, 77.5871, "Karnataka", False),
    "Chennai": (13.0689, 80.2747, "Tamil Nadu", False),
    "Mumbai": (19.0590, 72.8782, "Maharashtra", False),
    "Delhi": (28.6225, 77.2146, "Delhi NCR", False),
    "Pune": (18.5116, 73.8745, "Maharashtra", False),
}

# 28 distinct food categories with realistic dish templates:
# (name, veg_type, jain_friendly, spice_level, allergens, base_price, prep_minutes)
CATEGORY_DISHES: dict[str, tuple[str, list[tuple[str, str, bool, int, list[str], int, int]]]] = {
    "Andhra Meals": (
        "Andhra",
        [
            ("Guntur Gongura Pappu Meal", "veg", False, 4, [], 220, 18),
            ("Vijayawada Veg Banana Leaf Meal", "veg", False, 3, ["dairy"], 240, 20),
            ("Nellore Chepala Pulusu Rice Bowl", "nonveg", False, 4, ["shellfish"], 320, 24),
            ("Andhra Mirchi Kodi Fry Meal", "nonveg", False, 5, [], 310, 22),
            ("Pesarattu Upma With Ginger Pachadi", "veg", False, 2, [], 150, 14),
            ("Avakaya Mudda Pappu Ghee Rice", "veg", False, 3, ["dairy"], 195, 15),
        ],
    ),
    "Telangana Specials": (
        "Telangana",
        [
            ("Telangana Sarvapindi (2 pcs)", "veg", False, 3, ["peanut"], 130, 16),
            ("Sakinalu & Pachi Pulusu Combo", "veg", False, 2, [], 145, 12),
            ("Bagara Rice & Natu Kodi Pulusu", "nonveg", False, 4, [], 330, 25),
            ("Kollapur Spicy Mutton Curry Bowl", "nonveg", False, 5, [], 380, 28),
            ("Pachi Pulusu With Jowar Roti", "veg", False, 3, [], 165, 16),
            ("Warangal Mirchi Bajji Platter", "veg", False, 4, [], 125, 13),
        ],
    ),
    "Biryani": (
        "Biryani",
        [
            ("Hyderabadi Kachhi Dum Biryani", "nonveg", False, 4, ["dairy"], 299, 26),
            ("Zafrani Paneer Subz Biryani", "veg", False, 2, ["dairy", "tree_nut"], 255, 22),
            ("Egg Dum Masala Biryani", "egg", False, 3, ["egg", "dairy"], 240, 22),
            ("Ulava Charu Chicken Biryani", "nonveg", False, 4, ["dairy"], 325, 26),
        ],
    ),
    "South Indian": (
        "South Indian",
        [
            ("Udupi Mini Tiffin Platter", "veg", False, 1, ["dairy"], 175, 14),
            ("Bisibelebath With Boondi", "veg", False, 2, ["dairy", "tree_nut"], 180, 16),
            ("Gongura Gutti Vankaya Rice", "veg", False, 3, ["peanut"], 205, 18),
            ("Classic Curd Rice With Pomegranate", "veg", True, 0, ["dairy"], 140, 10),
        ],
    ),
    "North Indian": (
        "North Indian",
        [
            ("Dal Makhani & Butter Naan Combo", "veg", False, 1, ["dairy", "gluten"], 265, 22),
            ("Jain Shahi Paneer With Jeera Rice", "veg", True, 1, ["dairy", "tree_nut"], 285, 20),
            ("Amritsari Chole Kulche", "veg", False, 2, ["gluten", "dairy"], 210, 18),
            ("Homestyle Egg Curry & Phulka", "egg", False, 2, ["egg", "gluten"], 220, 19),
        ],
    ),
    "Dosa": (
        "South Indian",
        [
            ("Mysore Ghee Roast Masala Dosa", "veg", False, 3, ["dairy"], 145, 13),
            ("Karam Podi Onion Dosa", "veg", False, 4, [], 135, 12),
            ("Plain Crisp Jain Rava Dosa", "veg", True, 1, ["gluten"], 125, 12),
            ("Egg Pepper Roast Dosa", "egg", False, 3, ["egg"], 165, 14),
        ],
    ),
    "Idli": (
        "South Indian",
        [
            ("Guntur Ghee Karam Button Idli", "veg", False, 3, ["dairy"], 120, 10),
            ("Soft Steamed Mallige Idli (3 pcs)", "veg", True, 0, [], 95, 9),
            ("Thatte Idli With Sambar & Chutney", "veg", False, 1, ["dairy"], 115, 11),
            ("Sambar Dip Mini Idli Bowl", "veg", False, 2, [], 125, 10),
        ],
    ),
    "Breakfast & Tiffins": (
        "Breakfast & Tiffins",
        [
            ("Puri Bhaji With Chana Masala", "veg", False, 2, ["gluten"], 130, 13),
            ("Kanchipuram Ghee Pongal & Vada", "veg", True, 1, ["dairy", "tree_nut"], 140, 12),
            ("Punugulu With Tomato Chutney", "veg", False, 3, [], 110, 12),
            ("Masala Omelette Toast Breakfast", "egg", False, 2, ["egg", "gluten", "dairy"], 145, 11),
        ],
    ),
    "Pizzas": (
        "Pizzas",
        [
            ("Wood-Fired Margherita Pizza", "veg", True, 0, ["gluten", "dairy"], 299, 20),
            ("Tandoori Paneer Tikka Pizza", "veg", False, 3, ["gluten", "dairy"], 369, 22),
            ("Spicy Chicken Pepperoni Pizza", "nonveg", False, 3, ["gluten", "dairy"], 419, 24),
            ("Farmhouse Veggie Supreme Pizza", "veg", False, 1, ["gluten", "dairy"], 349, 21),
        ],
    ),
    "Burgers": (
        "Burgers",
        [
            ("Crispy Aloo Tikki Cheese Burger", "veg", False, 2, ["gluten", "dairy"], 169, 14),
            ("Smoky Grilled Paneer Burger", "veg", False, 2, ["gluten", "dairy"], 229, 16),
            ("Fiery Peri-Peri Chicken Burger", "nonveg", False, 4, ["gluten", "dairy", "egg"], 249, 16),
            ("Classic Double Egg & Cheese Burger", "egg", False, 1, ["gluten", "dairy", "egg"], 199, 15),
        ],
    ),
    "Rolls & Wraps": (
        "Rolls & Wraps",
        [
            ("Kolkata Paneer Kathi Roll", "veg", False, 2, ["gluten", "dairy"], 165, 13),
            ("Double Egg Masala Kathi Roll", "egg", False, 3, ["gluten", "egg"], 155, 12),
            ("Smoked Chicken Tikka Wrap", "nonveg", False, 3, ["gluten", "dairy"], 205, 14),
            ("Crispy Falafel Hummus Wrap", "veg", False, 1, ["gluten"], 175, 13),
        ],
    ),
    "Momos": (
        "Momos",
        [
            ("Steamed Veg Darjeeling Momos (8 pcs)", "veg", False, 2, ["gluten", "soy"], 149, 14),
            ("Kurkure Paneer Momos (6 pcs)", "veg", False, 3, ["gluten", "dairy", "soy"], 189, 16),
            ("Chili Garlic Chicken Momos (8 pcs)", "nonveg", False, 4, ["gluten", "soy"], 199, 16),
            ("Jhol Soup Veg Momos Bowl", "veg", False, 3, ["gluten", "peanut", "soy"], 179, 15),
        ],
    ),
    "Tandoor & Kebabs": (
        "Tandoor & Kebabs",
        [
            ("Charred Malai Paneer Tikka", "veg", False, 1, ["dairy"], 265, 20),
            ("Angara Chicken Tikka (8 pcs)", "nonveg", False, 4, ["dairy"], 315, 22),
            ("Hara Bhara Veg Seekh Kebab", "veg", False, 2, ["gluten"], 230, 18),
            ("Mutton Galouti Kebab Platter", "nonveg", False, 3, ["dairy", "gluten"], 385, 24),
        ],
    ),
    "Chaat": (
        "Chaat",
        [
            ("Crispy Sev Dahi Puri (6 pcs)", "veg", False, 2, ["gluten", "dairy"], 115, 9),
            ("Mumbai Ragda Pattice Chaat", "veg", False, 2, [], 125, 10),
            ("Hyderabadi Spicy Pani Puri Kit", "veg", True, 3, ["gluten"], 99, 8),
            ("Raj Kachori Royal Chaat", "veg", False, 2, ["gluten", "dairy"], 155, 11),
        ],
    ),
    "Parotta & Flatbreads": (
        "Parotta & Flatbreads",
        [
            ("Malabar Parotta & Veg Kurma (2 pcs)", "veg", False, 2, ["gluten", "tree_nut"], 175, 16),
            ("Madurai Egg Kothu Parotta", "egg", False, 4, ["gluten", "egg"], 210, 17),
            ("Pepper Chicken Kothu Parotta", "nonveg", False, 4, ["gluten", "egg"], 245, 19),
            ("Flaky Garlic Lachha Paratha Set", "veg", False, 1, ["gluten", "dairy"], 140, 13),
        ],
    ),
    "Chinese": (
        "Chinese",
        [
            ("Veg Manchurian Gravy Bowl", "veg", False, 3, ["soy", "gluten"], 210, 16),
            ("Crispy Honey Chili Potato", "veg", False, 3, ["soy", "gluten"], 185, 14),
            ("Chili Chicken Dry Indo-Chinese", "nonveg", False, 4, ["soy", "egg", "gluten"], 265, 18),
            ("Jain Sweet Corn Vegetable Soup", "veg", True, 0, [], 145, 12),
        ],
    ),
    "Noodles": (
        "Noodles",
        [
            ("Street-Style Veg Hakka Noodles", "veg", False, 2, ["gluten", "soy"], 185, 15),
            ("Burnt Garlic Egg Noodles", "egg", False, 2, ["gluten", "soy", "egg"], 205, 16),
            ("Schezwan Chicken Chowmein", "nonveg", False, 4, ["gluten", "soy"], 235, 17),
            ("Chili Paneer Wok Noodles", "veg", False, 3, ["gluten", "soy", "dairy"], 225, 16),
        ],
    ),
    "Fried Rice": (
        "Fried Rice",
        [
            ("Wok-Tossed Veg Fried Rice", "veg", False, 1, ["soy"], 180, 15),
            ("Fiery Schezwan Paneer Fried Rice", "veg", False, 4, ["soy", "dairy"], 220, 16),
            ("Classic Egg Fried Rice", "egg", False, 2, ["soy", "egg"], 195, 15),
            ("Kaju Chicken Fried Rice", "nonveg", False, 2, ["soy", "tree_nut"], 255, 17),
        ],
    ),
    "Curries & Gravies": (
        "Curries & Gravies",
        [
            ("Velvety Paneer Butter Masala", "veg", True, 1, ["dairy", "tree_nut"], 265, 19),
            ("Kadai Subz Kolhapuri", "veg", False, 4, [], 225, 18),
            ("Andhra Kodi Kura Curry", "nonveg", False, 4, [], 295, 22),
            ("Dhaba Egg Masala Gravy", "egg", False, 3, ["egg"], 215, 18),
        ],
    ),
    "Seafood": (
        "Seafood",
        [
            ("Vizag Crispy Fish Fry", "nonveg", False, 4, ["shellfish"], 335, 22),
            ("Malabar Prawn Coconut Curry", "nonveg", False, 3, ["shellfish"], 385, 24),
            ("Goan Masala Calamari Roast", "nonveg", False, 4, ["shellfish"], 365, 23),
            ("Coastal Fish Curry & Steamed Rice", "nonveg", False, 3, ["shellfish"], 345, 22),
        ],
    ),
    "Street Food": (
        "Street Food",
        [
            ("Butter Pav Bhaji Extra Toast", "veg", False, 3, ["gluten", "dairy"], 149, 13),
            ("Vada Pav Duo With Dry Garlic Chutney", "veg", False, 3, ["gluten", "peanut"], 95, 10),
            ("Crispy Samosa Matar Chaat", "veg", False, 2, ["gluten"], 110, 11),
            ("Guntur Egg Bonda (4 pcs)", "egg", False, 4, ["egg"], 125, 12),
        ],
    ),
    "Desserts": (
        "Desserts",
        [
            ("Warm Gulab Jamun With Rabri", "veg", True, 0, ["dairy", "gluten"], 135, 9),
            ("Hyderabadi Double Ka Meetha", "veg", True, 0, ["dairy", "gluten", "tree_nut"], 155, 11),
            ("Qubani Ka Meetha & Cream", "veg", True, 0, ["dairy"], 165, 10),
            ("Tirupati Ghee Mysore Pak (4 pcs)", "veg", True, 0, ["dairy"], 145, 8),
        ],
    ),
    "Bakery & Cakes": (
        "Bakery & Cakes",
        [
            ("Belgian Dark Chocolate Truffle Pastry", "veg", True, 0, ["dairy", "gluten"], 160, 8),
            ("Fresh Fruit Almond Cake Slice", "egg", False, 0, ["egg", "dairy", "gluten", "tree_nut"], 175, 8),
            ("Warm Garlic Herb Cheese Bread", "veg", False, 1, ["dairy", "gluten"], 135, 12),
            ("Butter Croissant (2 pcs)", "egg", False, 0, ["egg", "dairy", "gluten"], 150, 8),
        ],
    ),
    "Ice Cream": (
        "Ice Cream",
        [
            ("Sitaphal Natural Scoop (Double)", "veg", True, 0, ["dairy"], 145, 6),
            ("Roasted Almond Fudge Sundae", "veg", True, 0, ["dairy", "tree_nut"], 185, 7),
            ("Tender Coconut Artisanal Tub", "veg", True, 0, ["dairy"], 210, 6),
            ("Mango Malai Kulfi Stick (2 pcs)", "veg", True, 0, ["dairy", "tree_nut"], 120, 6),
        ],
    ),
    "Juices & Shakes": (
        "Juices & Shakes",
        [
            ("Cold-Pressed Alphonso Mango Juice", "veg", True, 0, [], 120, 6),
            ("Classic Thick Oreo Milkshake", "veg", True, 0, ["dairy", "gluten", "soy"], 165, 7),
            ("Fresh Sugarcane Mint Cooler", "veg", True, 0, [], 85, 6),
            ("Badam Kesariya Milkshake", "veg", True, 0, ["dairy", "tree_nut"], 155, 7),
        ],
    ),
    "Tea & Coffee": (
        "Tea & Coffee",
        [
            ("Hyderabadi Irani Dum Chai (Flask)", "veg", True, 0, ["dairy"], 110, 8),
            ("Madras Degree Filter Coffee (Flask)", "veg", True, 0, ["dairy"], 125, 8),
            ("Adrak Elaichi Masala Chai", "veg", True, 0, ["dairy"], 90, 7),
            ("Iced Vanilla Cold Brew Coffee", "veg", True, 0, [], 155, 6),
        ],
    ),
    "Healthy": (
        "Healthy",
        [
            ("High-Protein Sprouts & Quinoa Khichdi", "veg", True, 1, [], 220, 16),
            ("Grilled Paneer Millet Power Bowl", "veg", False, 2, ["dairy"], 255, 17),
            ("Herb Chicken & Brown Rice Bowl", "nonveg", False, 1, [], 285, 18),
            ("Boiled Egg Avocado Toast Plate", "egg", False, 1, ["egg", "gluten"], 235, 13),
        ],
    ),
    "Salads & Bowls": (
        "Salads & Bowls",
        [
            ("Mediterranean Chickpea Salad Bowl", "veg", True, 0, [], 215, 11),
            ("Spicy Peanut Tofu Crunch Salad", "veg", False, 2, ["peanut", "soy"], 235, 12),
            ("Classic Egg & Herb Caesar Salad", "egg", False, 1, ["egg", "dairy", "gluten"], 245, 12),
            ("Char-Grilled Chicken Harvest Bowl", "nonveg", False, 2, ["dairy"], 285, 14),
        ],
    ),
}

# Kitchen blueprints covering every single category cleanly across cities
NEW_CITY_KITCHENS: list[tuple[str, str, list[str], int, bool]] = [
    ("Spice Courtyard", "Andhra Meals", ["Andhra Meals", "Biryani", "Curries & Gravies", "Seafood"], 2, True),
    ("Deccan Handi", "Telangana Specials", ["Telangana Specials", "Biryani", "Tandoor & Kebabs"], 2, True),
    ("Tiffin Express", "South Indian", ["South Indian", "Dosa", "Idli", "Breakfast & Tiffins", "Parotta & Flatbreads"], 1, True),
    ("Crust & Flame", "Pizzas", ["Pizzas", "Burgers", "Rolls & Wraps"], 2, True),
    ("Wok & Momo Street", "Chinese", ["Chinese", "Noodles", "Fried Rice", "Momos"], 2, True),
    ("Chaat & Chai House", "Chaat", ["Chaat", "Street Food", "Tea & Coffee", "Juices & Shakes"], 1, True),
    ("Sweet Crumb Creamery", "Desserts", ["Desserts", "Bakery & Cakes", "Ice Cream"], 2, True),
    ("Green Fork Kitchen", "Healthy", ["Healthy", "Salads & Bowls", "North Indian"], 2, True),
]

CORE_CITY_KITCHENS: list[tuple[str, str, list[str], int]] = [
    ("Guntur & Godavari Table", "Andhra Meals", ["Andhra Meals", "Telangana Specials", "Curries & Gravies", "Seafood"], 2),
    ("Urban Oven & Grill", "Pizzas", ["Pizzas", "Burgers", "Rolls & Wraps", "Tandoor & Kebabs"], 2),
    ("Momo & Wok Bar", "Momos", ["Momos", "Noodles", "Fried Rice", "Chinese"], 2),
    ("Chaat Parotta Junction", "Chaat", ["Chaat", "Parotta & Flatbreads", "Breakfast & Tiffins", "Street Food"], 1),
    ("Ovenbird Bakery & Gelato", "Bakery & Cakes", ["Bakery & Cakes", "Ice Cream", "Desserts", "Tea & Coffee", "Juices & Shakes"], 2),
    ("Fresh Bowl Collective", "Salads & Bowls", ["Salads & Bowls", "Healthy", "Dosa", "Idli", "North Indian"], 2),
]


def main() -> None:
    rng = random.Random(42)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    restaurants: list[dict] = []
    dishes: list[dict] = []
    r_idx = 1
    d_idx = 1

    for city, (base_lat, base_lng, state, is_new) in CITY_SPECS.items():
        if is_new:
            blueprints = NEW_CITY_KITCHENS
            for k_i, (k_name, primary_cuisine, categories, price_band, default_open) in enumerate(blueprints):
                # Keep Kollapur fully open; close one demo late-night kitchen in Warangal & Vijayawada
                is_open = default_open
                if city in ("Warangal", "Vijayawada") and k_i == 7:
                    is_open = False
                rid = f"EXT-R{r_idx:03d}"
                r_idx += 1
                lat = round(base_lat + rng.uniform(-0.025, 0.025), 4)
                lng = round(base_lng + rng.uniform(-0.025, 0.025), 4)
                rating = round(rng.uniform(3.9, 4.9), 1)
                cat_summary = ", ".join(categories[:3])
                restaurants.append(
                    {
                        "id": rid,
                        "name": f"{city} {k_name}",
                        "city": city,
                        "state": state,
                        "cuisine": primary_cuisine,
                        "description": (
                            f"Simulated demo kitchen in {city}, {state} serving {cat_summary}. "
                            "Fictional menu, prices, and delivery ETAs for Twiggy Genie evaluation."
                        ),
                        "lat": lat,
                        "lng": lng,
                        "rating": rating,
                        "open_hours": "08:00-23:00" if is_open else "18:00-21:00",
                        "is_open": is_open,
                        "price_band": price_band,
                        "dataset_source": "extension",
                        "is_simulated": True,
                    }
                )
                for cat in categories:
                    _, templates = CATEGORY_DISHES[cat]
                    for name, veg_type, jain_ok, spice, allergens, base_price, prep in templates:
                        # Light realistic city pricing jitter
                        price = float(max(60, round((base_price + rng.randint(-15, 25)) / 5) * 5))
                        dishes.append(
                            {
                                "id": f"EXT-D{d_idx:04d}",
                                "restaurant_id": rid,
                                "name": name,
                                "category": cat,
                                "veg_type": veg_type,
                                "jain_friendly": jain_ok,
                                "spice_level": spice,
                                "allergens": list(allergens),
                                "price": price,
                                "prep_minutes": max(6, prep + rng.randint(-2, 3)),
                                "rating": round(rng.uniform(3.9, 4.9), 1),
                                "dataset_source": "extension",
                                "is_simulated": True,
                            }
                        )
                        d_idx += 1
        else:
            for k_name, primary_cuisine, categories, price_band in CORE_CITY_KITCHENS:
                rid = f"EXT-R{r_idx:03d}"
                r_idx += 1
                lat = round(base_lat + rng.uniform(-0.03, 0.03), 4)
                lng = round(base_lng + rng.uniform(-0.03, 0.03), 4)
                rating = round(rng.uniform(4.0, 4.9), 1)
                cat_summary = ", ".join(categories[:3])
                restaurants.append(
                    {
                        "id": rid,
                        "name": f"{k_name} ({city})",
                        "city": city,
                        "state": state,
                        "cuisine": primary_cuisine,
                        "description": (
                            f"Simulated extension kitchen in {city} featuring {cat_summary}. "
                            "Fictional menu and ETA data separate from the core competition dataset."
                        ),
                        "lat": lat,
                        "lng": lng,
                        "rating": rating,
                        "open_hours": "08:30-23:30",
                        "is_open": True,
                        "price_band": price_band,
                        "dataset_source": "extension",
                        "is_simulated": True,
                    }
                )
                for cat in categories:
                    _, templates = CATEGORY_DISHES[cat]
                    for name, veg_type, jain_ok, spice, allergens, base_price, prep in templates:
                        price = float(max(65, round((base_price + rng.randint(-10, 30)) / 5) * 5))
                        dishes.append(
                            {
                                "id": f"EXT-D{d_idx:04d}",
                                "restaurant_id": rid,
                                "name": name,
                                "category": cat,
                                "veg_type": veg_type,
                                "jain_friendly": jain_ok,
                                "spice_level": spice,
                                "allergens": list(allergens),
                                "price": price,
                                "prep_minutes": max(6, prep + rng.randint(-2, 3)),
                                "rating": round(rng.uniform(4.0, 4.9), 1),
                                "dataset_source": "extension",
                                "is_simulated": True,
                            }
                        )
                        d_idx += 1

    (OUT_DIR / "restaurants_ext.json").write_text(
        json.dumps(restaurants, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (OUT_DIR / "dishes_ext.json").write_text(
        json.dumps(dishes, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    cats = sorted({d["category"] for d in dishes})
    cities = sorted({r["city"] for r in restaurants})
    print(f"Generated {len(restaurants)} extension restaurants and {len(dishes)} extension dishes")
    print(f"Cities ({len(cities)}): {', '.join(cities)}")
    print(f"Categories ({len(cats)}): {', '.join(cats)}")


if __name__ == "__main__":
    main()
