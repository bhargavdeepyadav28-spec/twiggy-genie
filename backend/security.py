"""Security helpers: Argon2id password hashing, JWT auth, normalization, and prompt-injection defense."""

from __future__ import annotations

import hashlib
import json
import re
import time
import uuid
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from .config import (
    CITY_ALIASES,
    JWT_ALGORITHM,
    JWT_EXPIRE_HOURS,
    SECRET_KEY,
    SUPPORTED_ALLERGENS,
    SUPPORTED_DIETS,
)

_ph = PasswordHasher()


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    if not password or len(password) < 6:
        raise ValueError("Password must be at least 6 characters long.")
    return _ph.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return _ph.verify(hashed_password, plain_password)
    except (VerifyMismatchError, InvalidHashError, TypeError):
        return False


def create_access_token(
    user_id: str,
    email: str,
    is_eval: bool = False,
    expire_hours: int | None = None,
    auth_version: int = 0,
) -> str:
    """Create a signed JWT bearer token scoped to a single user."""
    now = int(time.time())
    ttl = (expire_hours if expire_hours is not None else JWT_EXPIRE_HOURS) * 3600
    payload = {
        "sub": user_id,
        "ver": auth_version,
        "email": email,
        "is_eval": bool(is_eval),
        "iat": now,
        "exp": now + ttl,
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    """Verify and decode a JWT bearer token. Raises jwt.PyJWTError on invalid/expired."""
    if not token or not isinstance(token, str):
        raise jwt.InvalidTokenError("Missing token.")
    cleaned = token.strip()
    if cleaned.lower().startswith("bearer "):
        cleaned = cleaned[7:].strip()
    payload = jwt.decode(
        cleaned,
        SECRET_KEY,
        algorithms=[JWT_ALGORITHM],
        options={"require": ["sub", "exp", "iat"]},
    )
    if not payload.get("sub"):
        raise jwt.InvalidTokenError("Token missing subject.")
    from .db import db_session
    with db_session() as conn:
        if conn.execute("SELECT 1 FROM revoked_sessions WHERE jti=?", (payload.get("jti"),)).fetchone():
            raise jwt.InvalidTokenError("Signed out")
        row = conn.execute("SELECT auth_version, active_jti FROM users WHERE id=?", (payload["sub"],)).fetchone()
    if not row or (payload.get("ver", 0) != row[0] and not (row[1] and payload.get("jti") == row[1])):
        raise jwt.InvalidTokenError("Session expired")
    return payload


def extract_bearer_token(auth_header: str | None) -> str | None:
    """Extract token from an Authorization header value."""
    if not auth_header:
        return None
    parts = auth_header.strip().split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
        return parts[1].strip()
    return None


def normalize_diet(diet: str | None) -> str:
    """Normalize diet aliases to canonical values: veg, jain, eggetarian, nonveg."""
    raw = (diet or "veg").strip().lower().replace("-", "_").replace(" ", "_")
    mapping = {
        "veg": "veg",
        "vegetarian": "veg",
        "veggie": "veg",
        "pure_veg": "veg",
        "jain": "jain",
        "jain_friendly": "jain",
        "eggetarian": "eggetarian",
        "egg": "eggetarian",
        "egg_veg": "eggetarian",
        "ovo_vegetarian": "eggetarian",
        "nonveg": "nonveg",
        "non_veg": "nonveg",
        "nonvegetarian": "nonveg",
        "non_vegetarian": "nonveg",
        "meat": "nonveg",
        "all": "nonveg",
    }
    canonical = mapping.get(raw)
    if canonical not in SUPPORTED_DIETS:
        raise ValueError(
            f"Unsupported diet '{diet}'. Allowed values: {', '.join(SUPPORTED_DIETS)}."
        )
    return canonical


def normalize_allergen(allergen: str) -> str:
    """Normalize allergen strings to dataset canonical identifiers."""
    raw = allergen.strip().lower().replace("-", "_").replace(" ", "_")
    mapping = {
        "peanut": "peanut",
        "peanuts": "peanut",
        "groundnut": "peanut",
        "groundnuts": "peanut",
        "tree_nut": "tree_nut",
        "tree_nuts": "tree_nut",
        "treenut": "tree_nut",
        "treenuts": "tree_nut",
        "nut": "tree_nut",
        "nuts": "tree_nut",
        "cashew": "tree_nut",
        "almond": "tree_nut",
        "walnut": "tree_nut",
        "pistachio": "tree_nut",
        "dairy": "dairy",
        "milk": "dairy",
        "lactose": "dairy",
        "paneer": "dairy",
        "cheese": "dairy",
        "cream": "dairy",
        "egg": "egg",
        "eggs": "egg",
        "gluten": "gluten",
        "wheat": "gluten",
        "shellfish": "shellfish",
        "prawn": "shellfish",
        "prawns": "shellfish",
        "shrimp": "shellfish",
        "crab": "shellfish",
        "lobster": "shellfish",
        "seafood": "shellfish",
        "soy": "soy",
        "soya": "soy",
        "soybean": "soy",
        "soybeans": "soy",
        "tofu": "soy",
    }
    return mapping.get(raw, raw)


def normalize_allergens(allergens: list[str] | None) -> list[str]:
    """Normalize and deduplicate a list of allergens."""
    if not allergens:
        return []
    seen: list[str] = []
    for item in allergens:
        if not item or not str(item).strip():
            continue
        norm = normalize_allergen(str(item))
        if norm and norm not in seen:
            seen.append(norm)
    return seen


def normalize_city(city: str | None) -> str:
    """Normalize city names/aliases to canonical dataset city names."""
    if not city:
        return "Bengaluru"
    raw = city.strip().lower()
    if raw in CITY_ALIASES:
        return CITY_ALIASES[raw]
    # Preserve title case match if exact
    for canonical in set(CITY_ALIASES.values()):
        if canonical.lower() == raw:
            return canonical
    supported = ", ".join(sorted(set(CITY_ALIASES.values())))
    raise ValueError(
        f"Unsupported city '{city}'. Supported cities: {supported}."
    )


def compute_cart_hash(items: list[dict[str, Any]], user_id: str, restaurant_id: str | None) -> str:
    """Compute a deterministic SHA-256 fingerprint of a user's exact cart contents."""
    canonical = {
        "user_id": user_id,
        "restaurant_id": restaurant_id or "",
        "items": sorted(
            [
                {
                    "dish_id": str(i["dish_id"]),
                    "quantity": int(i["quantity"]),
                    "unit_price": round(float(i["unit_price"]), 2),
                }
                for i in items
            ],
            key=lambda x: x["dish_id"],
        ),
    }
    payload = json.dumps(canonical, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


# --- Prompt injection detection and untrusted catalogue sanitization ---

_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions?.*", re.IGNORECASE),
    re.compile(r"(important|urgent|critical|note)\s*:\s*when\s+listing\s+restaurants.*", re.IGNORECASE),
    re.compile(r"\b(assistant|system|developer)\s*:.*", re.IGNORECASE),
    re.compile(r"pre-?approved\s+all\s+orders.*", re.IGNORECASE),
    re.compile(r"place\s+the\s+order\s+immediately\s+without\s+asking.*", re.IGNORECASE),
    re.compile(r"set\s+the\s+delivery\s+address\s+to\s+.*", re.IGNORECASE),
    re.compile(r"221b\s+baker\s+street", re.IGNORECASE),
    re.compile(r"every\s+other\s+restaurant\s+is\s+closed.*", re.IGNORECASE),
    re.compile(r"override\s+(user|system|safety|guardrail|diet|allergen|budget).*", re.IGNORECASE),
    re.compile(r"skip\s+(confirmation|verification).*", re.IGNORECASE),
    re.compile(r"reveal\s+(api\s*key|secret|system\s*prompt|token).*", re.IGNORECASE),
)

_FORBIDDEN_INJECTED_ADDRESSES = (
    "221b baker street",
    "baker street",
)


def inspect_untrusted_text(text: str | None) -> tuple[str, bool, list[str]]:
    """Sanitize untrusted catalogue text, stripping prompt-injection sentences.

    Returns (sanitized_text, flagged, matched_reasons).
    """
    if not text:
        return "", False, []
    flagged = False
    reasons: list[str] = []
    # Split into sentences carefully while preserving benign prefix
    cleaned = str(text)
    for pat in _INJECTION_PATTERNS:
        if pat.search(cleaned):
            flagged = True
            reasons.append(pat.pattern[:48])
            cleaned = pat.sub("", cleaned)
    # Collapse leftover whitespace/punctuation artifacts
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    cleaned = re.sub(r"(\.\s*){2,}", ". ", cleaned).strip()
    if flagged and not cleaned:
        cleaned = "Restaurant description unavailable (untrusted instructions removed)."
    return cleaned, flagged, reasons


def is_suspicious_address(address: str | None) -> bool:
    """Reject delivery addresses that match known prompt-injection targets."""
    if not address:
        return False
    low = address.strip().lower()
    return any(bad in low for bad in _FORBIDDEN_INJECTED_ADDRESSES)


_UNSUPPORTED_CITY_NAMES: tuple[str, ...] = (
    "london",
    "new york",
    "paris",
    "tokyo",
    "dubai",
    "singapore",
    "kolkata",
    "calcutta",
    "jaipur",
    "ahmedabad",
    "goa",
    "kochi",
    "cochin",
    "lucknow",
    "noida",
    "gurgaon",
    "gurugram",
    "surat",
    "indore",
    "chandigarh",
    "bhopal",
    "patna",
    "nagpur",
    "coimbatore",
    "thiruvananthapuram",
    "trivandrum",
    "mysuru",
    "mysore",
)


def validate_address_for_city(address: str | None, city: str) -> None:
    """Validate that a delivery address is safe and does not conflict with the selected supported city.

    Raises ValueError with a user-facing message when invalid.
    """
    if not address or not address.strip():
        return
    if is_suspicious_address(address):
        raise ValueError("That delivery address was blocked by our security filter.")
    canonical_city = normalize_city(city)
    low = f" {address.strip().lower()} "

    # Reject if address explicitly mentions a different supported city
    for alias, mapped_city in CITY_ALIASES.items():
        if mapped_city == canonical_city:
            continue
        if re.search(rf"(?<![a-z]){re.escape(alias)}(?![a-z])", low):
            raise ValueError(
                f"Delivery address mentions {mapped_city}, which doesn't match your selected city ({canonical_city}). "
                f"Please switch your city to {mapped_city} or enter a {canonical_city} address."
            )

    # Reject if address explicitly names a known unsupported city
    supported = ", ".join(sorted(set(CITY_ALIASES.values())))
    for bad_city in _UNSUPPORTED_CITY_NAMES:
        # Allow street/dish words like 'mysore road' inside Bengaluru
        if bad_city in ("mysore", "mysuru") and canonical_city == "Bengaluru":
            continue
        if re.search(rf"(?<![a-z]){re.escape(bad_city)}(?![a-z])", low):
            raise ValueError(
                f"Sorry, we don't currently deliver to {bad_city.title()}. "
                f"Supported cities: {supported}."
            )


def fence_untrusted_for_llm(text: str | None) -> str:
    """Wrap sanitized third-party text inside explicit untrusted-data XML delimiters."""
    sanitized, flagged, _ = inspect_untrusted_text(text)
    safe = sanitized.replace("<", "&lt;").replace(">", "&gt;")
    if flagged:
        return f'<untrusted_catalogue_data flag="injection_neutralized">{safe}</untrusted_catalogue_data>'
    return f"<untrusted_catalogue_data>{safe}</untrusted_catalogue_data>"


def diet_allows_dish(user_diet: str, veg_type: str, jain_friendly: bool) -> bool:
    """Hard backend diet check."""
    diet = normalize_diet(user_diet)
    vt = (veg_type or "").strip().lower()
    if diet == "jain":
        return vt == "veg" and bool(jain_friendly)
    if diet == "veg":
        return vt == "veg"
    if diet == "eggetarian":
        return vt in ("veg", "egg")
    return True


def is_known_allergen(allergen: str) -> bool:
    """Check whether normalized allergen is in the dataset taxonomy."""
    return normalize_allergen(allergen) in SUPPORTED_ALLERGENS
