"""Catalogue HTTP endpoints."""
from __future__ import annotations
from typing import Any
from fastapi import Depends, Query
from .. import commerce, genie_agent
from ..commerce import CommerceError
from ..config import (
    CITY_COORDINATES,
    CITY_DEFAULT_ADDRESSES,
    CITY_LOCALITIES,
    CITY_METRO_RADIUS_KM,
    CITY_RADIUS_OVERRIDES_KM,
    CITY_STATES,
    DELIVERY_FEE_INR,
    FREE_DELIVERY_THRESHOLD,
    GST_RATE,
    HIGH_VALUE_THRESHOLD,
    REVERSE_GEOCODE_URL,
    SUPPORTED_ALLERGENS,
    SUPPORTED_DIETS,
)
from fastapi import APIRouter
from .deps import get_current_user, get_optional_user


router = APIRouter()


@router.get("/api/meta")
def meta():
    cats = commerce.list_cuisines_and_cities()
    return {
        "cities": cats["cities"] or list(CITY_COORDINATES.keys()),
        "supported_cities_count": len(CITY_COORDINATES),
        "city_states": CITY_STATES,
        "city_default_addresses": CITY_DEFAULT_ADDRESSES,
        "city_coordinates": {k: {"lat": v[0], "lng": v[1]} for k, v in CITY_COORDINATES.items()},
        "city_localities": CITY_LOCALITIES,
        "geocoding_configured": bool(REVERSE_GEOCODE_URL),
        "cuisines": cats["cuisines"],
        "categories": cats.get("categories", []),
        "categories_count": len(cats.get("categories", [])),
        "simulated_demo": True,
        "diets": list(SUPPORTED_DIETS),
        "allergens": list(SUPPORTED_ALLERGENS),
        "high_value_threshold": HIGH_VALUE_THRESHOLD,
        "free_delivery_threshold": FREE_DELIVERY_THRESHOLD,
        "delivery_fee": DELIVERY_FEE_INR,
        "gst_rate": GST_RATE,
        "gemini_configured": bool(genie_agent.get_active_gemini_key()),
    }


@router.get("/api/search/suggest")
def api_search_suggest(
    q: str = Query(default="", max_length=120),
    city: str | None = None,
    lat: float | None = Query(default=None, ge=-90, le=90),
    lng: float | None = Query(default=None, ge=-180, le=180),
    limit: int = Query(default=6, ge=1, le=12),
    user: dict[str, Any] | None = Depends(get_optional_user),
):
    return commerce.suggest_search(
        query=q,
        city=city,
        user_id=user["id"] if user else None,
        limit=limit,
        lat=lat,
        lng=lng,
    )


@router.get("/api/restaurants")
def api_search_restaurants(
    query: str | None = None,
    city: str | None = None,
    cuisine: str | None = None,
    min_rating: float | None = None,
    max_price_band: int | None = None,
    max_eta: int | None = None,
    include_closed: bool = True,
    lat: float | None = Query(default=None, ge=-90, le=90),
    lng: float | None = Query(default=None, ge=-180, le=180),
    limit: int = 40,
    user: dict[str, Any] | None = Depends(get_optional_user),
):
    if user:
        return commerce.search_restaurants(
            user_id=user["id"],
            query=query,
            city=user["city"],
            cuisine=cuisine,
            min_rating=min_rating,
            max_price_band=max_price_band,
            max_eta=max_eta,
            include_closed=include_closed,
            limit=limit,
        )
    # Public read-only catalogue browsing uses ephemeral SQL query without creating users
    from ..commerce import haversine_km, _row_to_restaurant_out
    from ..db import db_session
    from ..security import normalize_city

    target_city = normalize_city(city) if city else "Bengaluru"
    base_lat, base_lng = CITY_COORDINATES[target_city]
    radius_km = CITY_RADIUS_OVERRIDES_KM.get(target_city, CITY_METRO_RADIUS_KM)
    if lat is not None and lng is not None and haversine_km(lat, lng, base_lat, base_lng) <= radius_km:
        ulat, ulng = float(lat), float(lng)
    else:
        ulat, ulng = base_lat, base_lng
    clauses = ["city = ?"]
    params: list[Any] = [target_city]
    if not include_closed:
        clauses.append("is_open = 1")
    if cuisine and cuisine.strip():
        cq = f"%{cuisine.strip().lower()}%"
        clauses.append(
            "(LOWER(cuisine) LIKE ? OR EXISTS ("
            "SELECT 1 FROM dishes d2 WHERE d2.restaurant_id = restaurants.id AND LOWER(d2.category) LIKE ?"
            "))"
        )
        params.extend([cq, cq])
    if min_rating is not None:
        clauses.append("rating >= ?")
        params.append(float(min_rating))
    if max_price_band is not None:
        clauses.append("price_band <= ?")
        params.append(int(max_price_band))
    if query and query.strip():
        q = f"%{query.strip().lower()}%"
        clauses.append("(LOWER(name) LIKE ? OR LOWER(cuisine) LIKE ? OR LOWER(id) LIKE ?)")
        params.extend([q, q, q])
    with db_session() as conn:
        rows = conn.execute(
            f"SELECT * FROM restaurants WHERE {' AND '.join(clauses)} ORDER BY rating DESC, id ASC",
            params,
        ).fetchall()
        out = []
        for r in rows:
            item = _row_to_restaurant_out(r, ulat, ulng, avg_prep=16, matching_dish_count=25)
            if max_eta is not None and item["estimated_eta_minutes"] > max_eta:
                continue
            out.append(item)
    return {
        "ok": True,
        "city": target_city,
        "total_found": len(out),
        "restaurants": out[: max(1, min(limit, 50))],
    }


@router.get("/api/dishes/cities")
def cities_with_dishes(query: str = Query(min_length=1,max_length=120)):
    from ..db import db_session
    clauses, params = ["r.is_open=1"], []
    commerce.match_dish(clauses,params,query)
    with db_session() as conn:
        rows=conn.execute("SELECT r.city, count(*) AS matches FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id WHERE " +
                          " AND ".join(clauses) + " GROUP BY r.city ORDER BY matches DESC,r.city",params)
        return {"ok": True, "cities":[dict(row) for row in rows]}


@router.get("/api/dishes/public")
def api_public_dishes(
    query: str | None = None,
    city: str | None = None,
    cuisine: str | None = None,
    diet: str | None = None,
    max_price: float | None = None,
    min_rating: float | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    max_eta: int | None = None,
    lat: float | None = Query(default=None, ge=-90, le=90),
    lng: float | None = Query(default=None, ge=-180, le=180),
    limit: int = Query(default=24, ge=1, le=50),
):
    """Read-only dish discovery for guests browsing before signing in."""
    from ..commerce import _row_to_dish_out, haversine_km
    from ..db import db_session
    from ..security import diet_allows_dish, normalize_city

    target_city = normalize_city(city) if city else "Bengaluru"
    base_lat, base_lng = CITY_COORDINATES[target_city]
    radius_km = CITY_RADIUS_OVERRIDES_KM.get(target_city, CITY_METRO_RADIUS_KM)
    if lat is not None and lng is not None and haversine_km(lat, lng, base_lat, base_lng) <= radius_km:
        ulat, ulng = float(lat), float(lng)
    else:
        ulat, ulng = base_lat, base_lng

    clauses = ["r.city = ?", "r.is_open = 1"]
    params: list[Any] = [target_city]
    if cuisine and cuisine.strip():
        commerce.match_category(clauses, params, cuisine)
    if query and query.strip():
        q = f"%{query.strip().lower()}%"
        commerce.match_dish(clauses, params, query)
    if max_price is not None:
        clauses.append("d.price <= ?")
        params.append(float(max_price))
    if min_rating is not None:
        clauses.append("d.rating >= ?")
        params.append(float(min_rating))
    if min_spice is not None:
        clauses.append("d.spice_level >= ?")
        params.append(int(min_spice))
    if max_spice is not None:
        clauses.append("d.spice_level <= ?")
        params.append(int(max_spice))

    order_sql = "ORDER BY d.rating DESC, d.price ASC"
    order_params: list[Any] = []
    if query and query.strip():
        ql = f"%{query.strip().lower()}%"
        order_sql = "ORDER BY CASE WHEN LOWER(d.name) LIKE ? THEN 0 WHEN LOWER(d.category) LIKE ? THEN 1 ELSE 2 END, d.rating DESC, d.price ASC"
        order_params.extend([ql, ql])
    elif cuisine and cuisine.strip():
        cl = f"%{cuisine.strip().lower()}%"
        order_sql = "ORDER BY CASE WHEN LOWER(d.category) LIKE ? THEN 0 ELSE 1 END, d.rating DESC, d.price ASC"
        order_params.append(cl)

    with db_session() as conn:
        rows = conn.execute(
            f"""
            SELECT d.*, r.name AS rest_name, r.city AS rest_city, r.cuisine AS rest_cuisine,
                   r.is_open AS rest_is_open, r.lat AS rest_lat, r.lng AS rest_lng
            FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id
            WHERE {' AND '.join(clauses)}
            {order_sql}
            """,
            params + order_params,
        ).fetchall()
        out = []
        for r in rows:
            if diet and not diet_allows_dish(diet, r["veg_type"], bool(r["jain_friendly"])):
                continue
            item = _row_to_dish_out(r, ulat, ulng)
            if max_eta is not None and item["eta_minutes"] > max_eta:
                continue
            out.append(item)
            if len(out) >= limit:
                break
    return {
        "ok": True,
        "city": target_city,
        "public_preview": True,
        "total_found": len(out),
        "dishes": out,
    }


@router.get("/api/restaurants/{restaurant_id}/menu")
def api_get_menu(
    restaurant_id: str,
    query: str | None = None,
    diet: str | None = None,
    exclude_allergens: str | None = None,
    max_price: float | None = None,
    min_rating: float | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    max_eta: int | None = None,
    include_restricted: bool = False,
    user: dict[str, Any] | None = Depends(get_optional_user),
):
    excl = [x.strip() for x in exclude_allergens.split(",") if x.strip()] if exclude_allergens else None
    if user:
        return commerce.get_menu(
            user_id=user["id"],
            restaurant_id=restaurant_id,
            query=query,
            diet=diet,
            exclude_allergens=excl,
            max_price=max_price,
            min_rating=min_rating,
            min_spice=min_spice,
            max_spice=max_spice,
            max_eta=max_eta,
            include_restricted=include_restricted,
        )
    # Public menu browse (non-authenticated preview)
    from ..commerce import _row_to_dish_out, _row_to_restaurant_out
    from ..db import db_session
    from ..security import diet_allows_dish, normalize_allergens

    excl_norm = set(normalize_allergens(excl))
    with db_session() as conn:
        rest = conn.execute(
            "SELECT * FROM restaurants WHERE UPPER(id) = UPPER(?)", (restaurant_id.strip(),)
        ).fetchone()
        if not rest:
            raise CommerceError("RESTAURANT_NOT_FOUND", "Restaurant not found.", 404)
        ulat, ulng = CITY_COORDINATES[rest["city"]]
        rows = conn.execute(
            """
            SELECT d.*, r.name AS rest_name, r.city AS rest_city, r.cuisine AS rest_cuisine,
                   r.is_open AS rest_is_open, r.lat AS rest_lat, r.lng AS rest_lng
            FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id
            WHERE d.restaurant_id = ? ORDER BY d.rating DESC, d.price ASC
            """,
            (rest["id"],),
        ).fetchall()
        dishes = []
        filtered = 0
        for r in rows:
            d = _row_to_dish_out(r, ulat, ulng)
            if diet and not diet_allows_dish(diet, d["veg_type"], d["jain_friendly"]):
                filtered += 1
                continue
            if excl_norm & set(d["allergens"]):
                filtered += 1
                continue
            if query and query.strip().lower() not in d["name"].lower():
                continue
            if max_price is not None and d["price"] > max_price:
                continue
            if min_rating is not None and d["rating"] < min_rating:
                continue
            if min_spice is not None and d["spice_level"] < min_spice:
                continue
            if max_spice is not None and d["spice_level"] > max_spice:
                continue
            if max_eta is not None and d["eta_minutes"] > max_eta:
                continue
            dishes.append(d)
        return {
            "ok": True,
            "restaurant": _row_to_restaurant_out(rest, ulat, ulng),
            "applied_diet": diet or "all",
            "excluded_allergens": sorted(excl_norm),
            "total_dishes": len(dishes),
            "filtered_out_count": filtered,
            "dishes": dishes,
        }


@router.get("/api/dishes/search")
def api_search_dishes(
    query: str | None = None,
    city: str | None = None,
    cuisine: str | None = None,
    diet: str | None = None,
    exclude_allergens: str | None = None,
    max_price: float | None = None,
    min_rating: float | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    max_eta: int | None = None,
    sort_by: str = "rating",
    limit: int = 24,
    user: dict[str, Any] = Depends(get_current_user),
):
    excl = [x.strip() for x in exclude_allergens.split(",") if x.strip()] if exclude_allergens else None
    return commerce.search_dishes(
        user_id=user["id"],
        query=query,
        city=user["city"],
        cuisine=cuisine,
        diet=diet,
        exclude_allergens=excl,
        max_price=max_price,
        min_rating=min_rating,
        min_spice=min_spice,
        max_spice=max_spice,
        max_eta=max_eta,
        sort_by=sort_by,
        limit=limit,
    )


@router.get("/api/recommendations")
def api_recommendations(
    hour_ist: int | None = Query(default=None, ge=0, le=23),
    limit: int = Query(default=8, ge=1, le=20),
    user: dict[str, Any] = Depends(get_current_user),
):
    return commerce.get_recommendations(user_id=user["id"], hour_ist=hour_ist, limit=limit)
