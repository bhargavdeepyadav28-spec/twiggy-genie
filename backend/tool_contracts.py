"""Flat wire schemas. Validate success fields without dropping optional commerce fields."""
from pydantic import model_validator, BaseModel, ConfigDict

class Payload(BaseModel):
    model_config = ConfigDict(extra="allow", strict=True)

class Error(Payload):
    ok: bool
    error_code: str
    message: str

class CartData(Payload):
    items: list[dict]
    total_amount: float

class OrderData(Payload):
    id: str
    status: str
    total_amount: float
    eta_minutes: int

class PreviewData(CartData):
    confirmation_id: str
    requires_extra_confirmation: bool

class RestaurantData(Payload):
    restaurants: list[dict]
    total_found: int

class MenuData(Payload):
    dishes: list[dict]

class ProfileData(Payload):
    profile: dict

def result(model):
    def validate(value):
        (Error if value.get("ok") is False else model).model_validate(value)
        return value
    success=model.model_json_schema()
    error=Error.model_json_schema()
    schema={"type":"object","properties":{**success["properties"],**error["properties"]},
            "anyOf":[success,error],"additionalProperties":True}
    class WireResult(BaseModel):
        model_config = ConfigDict(extra="allow", json_schema_extra=schema)
        @model_validator(mode="before")
        @classmethod
        def check(cls, value):
            return validate(value)
    WireResult.__name__=model.__name__+"Result"
    return WireResult

Profile=result(ProfileData)
Cart=result(CartData)
Order=result(OrderData)
Restaurants=result(RestaurantData)
Menu=result(MenuData)
Preview=result(PreviewData)
