"""Typed Pydantic v2 schemas shared by REST API and MCP tools."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel as PydanticModel, ConfigDict, Field, field_validator


class BaseModel(PydanticModel):
    model_config = ConfigDict(allow_inf_nan=False)

    @field_validator("message", "name", check_fields=False)
    @classmethod
    def nonblank(cls, value):
        if isinstance(value, str) and not value.strip():
            raise ValueError("Enter a non-empty value.")
        return value.strip() if isinstance(value, str) else value



# --- Auth & Profile ---


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=200)
    password: str = Field(..., min_length=6, max_length=200)
    name: str = Field(..., min_length=1, max_length=120)
    address: str | None = Field(default=None, max_length=300)
    city: str = Field(default="Bengaluru")
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    diet: str = Field(default="veg")
    allergens: list[str] = Field(default_factory=list)
    default_budget: float = Field(default=500, gt=0, le=100000)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=200)
    password: str = Field(..., min_length=1, max_length=200)


class EvalTokenRequest(BaseModel):
    diet: str = Field(default="veg", description="veg, jain, eggetarian, or nonveg")
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(default="Bengaluru")
    budget: float = Field(default=500, gt=0, le=100000)
    name: str | None = Field(default=None, max_length=120)
    address: str | None = Field(default=None, max_length=300)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)


class ProfileUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    address: str | None = Field(default=None, min_length=3, max_length=300)
    city: str | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    diet: str | None = None
    allergens: list[str] | None = None
    default_budget: float | None = Field(default=None, gt=0, le=100000)
    language: Literal["en", "hinglish", "hi", "te"] | None = None
    voice_enabled: bool | None = None
    voice_tts: bool | None = None
    voice_lang: Literal["en-IN", "hi-IN", "te-IN"] | None = None
    clear_incompatible_cart: bool = False


class ReverseGeocodeRequest(BaseModel):
    lat: float = Field(..., ge=-90, le=90)
    lng: float = Field(..., ge=-180, le=180)


class SavedAddressCreateRequest(BaseModel):
    label: str = Field(..., min_length=1, max_length=40)
    address: str | None = Field(default=None, max_length=400)
    city: str
    full_name: str = Field(default="", max_length=120)
    mobile: str = Field(default="", max_length=20)
    house_no: str = Field(default="", max_length=80)
    building: str = Field(default="", max_length=120)
    street_locality: str = Field(default="", max_length=200)
    landmark: str = Field(default="", max_length=160)
    state: str = Field(default="", max_length=80)
    pincode: str = Field(default="", max_length=12)
    instructions: str = Field(default="", max_length=240)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    is_default: bool = False


class SavedAddressUpdateRequest(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=40)
    address: str | None = Field(default=None, max_length=400)
    city: str | None = None
    full_name: str | None = Field(default=None, max_length=120)
    mobile: str | None = Field(default=None, max_length=20)
    house_no: str | None = Field(default=None, max_length=80)
    building: str | None = Field(default=None, max_length=120)
    street_locality: str | None = Field(default=None, max_length=200)
    landmark: str | None = Field(default=None, max_length=160)
    state: str | None = Field(default=None, max_length=80)
    pincode: str | None = Field(default=None, max_length=12)
    instructions: str | None = Field(default=None, max_length=240)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    is_default: bool | None = None


class SavedAddressDefaultRequest(BaseModel):
    clear_incompatible_cart: bool = False


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=200)
    new_password: str = Field(..., min_length=6, max_length=200)


class UserProfile(BaseModel):
    id: str
    email: str
    name: str
    address: str
    city: str
    lat: float
    lng: float
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str]
    default_budget: float
    language: str = "en"
    voice_enabled: bool = True
    voice_tts: bool = False
    voice_lang: str = "en-IN"
    is_eval: bool = False


class AuthResponse(BaseModel):
    token: str
    user: UserProfile


class EvalTokenResponse(BaseModel):
    token: str
    user_id: str
    profile: UserProfile


# --- Restaurants & Dishes ---


class DishOut(BaseModel):
    id: str
    restaurant_id: str
    restaurant_name: str
    restaurant_city: str
    restaurant_cuisine: str
    restaurant_is_open: bool
    name: str
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: float
    prep_minutes: int
    travel_minutes: int
    eta_minutes: int
    rating: float
    distance_km: float


class RestaurantOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    description_note: str | None = None
    injection_flagged: bool = False
    lat: float
    lng: float
    distance_km: float
    travel_minutes: int
    estimated_eta_minutes: int
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    matching_dish_count: int | None = None


class RestaurantListResult(BaseModel):
    ok: bool = True
    city: str
    total_found: int
    restaurants: list[RestaurantOut]
    note: str | None = None


class MenuResult(BaseModel):
    ok: bool = True
    restaurant: RestaurantOut
    applied_diet: str
    excluded_allergens: list[str]
    total_dishes: int
    filtered_out_count: int
    dishes: list[DishOut]


class DishSearchResult(BaseModel):
    ok: bool = True
    city: str
    applied_diet: str
    excluded_allergens: list[str]
    total_found: int
    dishes: list[DishOut]


# --- Cart ---


class CartItemOut(BaseModel):
    dish_id: str
    name: str
    restaurant_id: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    unit_price: float
    quantity: int
    line_total: float
    prep_minutes: int


class CartOut(BaseModel):
    ok: bool = True
    user_id: str
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    restaurant_city: str | None = None
    restaurant_is_open: bool | None = None
    cart_version: int
    item_count: int
    items: list[CartItemOut]
    subtotal: float
    delivery_fee: float
    tax: float
    total_amount: float
    eta_minutes: int
    delivery_address: str
    requires_extra_confirmation: bool = False


class AddToCartRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=50)


class UpdateCartItemRequest(BaseModel):
    dish_id: str
    quantity: int = Field(..., ge=0, le=50)


class ReplaceCartItemRequest(BaseModel):
    old_dish_id: str
    new_dish_id: str
    quantity: int | None = Field(default=None, ge=1, le=50)


# --- Preview & Orders ---


class PreviewOrderRequest(BaseModel):
    max_budget: float | None = Field(default=None, gt=0)


class PreviewOrderOut(BaseModel):
    ok: bool = True
    confirmation_id: str
    cart_version: int
    restaurant_id: str
    restaurant_name: str
    items: list[CartItemOut]
    subtotal: float
    delivery_fee: float
    tax: float
    total_amount: float
    eta_minutes: int
    delivery_address: str
    explicit_budget: float | None = None
    within_budget: bool = True
    requires_extra_confirmation: bool = False
    extra_confirmation_reason: str | None = None
    expires_at: int
    message: str


class PlaceOrderRequest(BaseModel):
    delivery_instructions: str = Field(default="", max_length=200)
    confirmation_id: str
    confirm_high_value: bool = False
    max_budget: float | None = Field(default=None, gt=0)


class OrderItemOut(BaseModel):
    dish_id: str
    dish_name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    unit_price: float
    quantity: int
    line_total: float
    prep_minutes: int


class OrderOut(BaseModel):
    delivery_instructions: str = ""
    ok: bool = True
    id: str
    user_id: str
    restaurant_id: str
    restaurant_name: str
    status: str
    status_history: list[dict[str, Any]]
    subtotal: float
    delivery_fee: float
    tax: float
    total_amount: float
    eta_minutes: int
    remaining_minutes: int
    delivery_address: str
    placed_at: int
    updated_at: int
    cancelled_at: int | None = None
    cancel_reason: str | None = None
    can_cancel: bool
    items: list[OrderItemOut]


class CancelOrderRequest(BaseModel):
    reason: str = Field(default="Cancelled by user", max_length=250)


# --- Genie Chat ---


class GenieChatRequest(BaseModel):
    confirmation_id: str | None = Field(default=None, max_length=128)
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: str | None = Field(default=None, min_length=1, max_length=64)
    confirm_pending: bool = False
    confirm_high_value: bool = False


# --- Group Orders ---


class CreateGroupOrderRequest(BaseModel):
    restaurant_id: str
    title: str = Field(default="Team Feast", min_length=1, max_length=120)


class AddGroupItemRequest(BaseModel):
    participant_name: str = Field(..., min_length=1, max_length=80)
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=20)
