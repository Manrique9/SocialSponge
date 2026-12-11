from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import (AfterValidator, BaseModel, ConfigDict, EmailStr, Field, PlainSerializer,
                      model_validator)


def _naive_utc(v: datetime) -> datetime:
    return v.astimezone(timezone.utc).replace(tzinfo=None) if v.tzinfo else v


# Accepts any ISO-8601 datetime, uses naive UTC internally, always serializes with a trailing Z.
UTCDateTime = Annotated[
    datetime,
    AfterValidator(_naive_utc),
    PlainSerializer(lambda d: d.isoformat() + "Z", return_type=str, when_used="json"),
]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ----------------------------------------------------------------------------- auth
class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str | None = Field(None, max_length=80)
    username: str | None = Field(None, min_length=3, max_length=40, pattern=r"^[A-Za-z0-9_.]+$")
    referral: str | None = Field(None, max_length=80)


class LoginIn(BaseModel):
    identifier: str = Field(min_length=1, description="email or username")
    password: str


class RefreshIn(BaseModel):
    refresh_token: str


class ForgotIn(BaseModel):
    email: EmailStr


class ResetIn(BaseModel):
    email: EmailStr
    code: str = Field(min_length=6, max_length=6)
    new_password: str = Field(min_length=8, max_length=128)


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


# ----------------------------------------------------------------------------- users
class UserBrief(ORM):
    id: int
    username: str
    display_name: str
    avatar_url: str | None = None


class InterestOut(ORM):
    id: int
    name: str
    emoji: str
    category_id: int | None = None
    is_custom: bool = False


class ProfileOut(BaseModel):
    id: int
    email: str | None = None  # only included for the owner
    username: str
    display_name: str
    bio: str
    avatar_url: str | None
    role: str
    headline: str  # e.g. "Organizer • Photography, Chess"
    interests: list[InterestOut]
    events_count: int
    following_count: int
    followers_count: int
    is_following: bool | None = None


class ProfileUpdate(BaseModel):
    display_name: str | None = Field(None, min_length=1, max_length=80)
    bio: str | None = Field(None, max_length=500)
    avatar_url: str | None = Field(None, max_length=500)
    username: str | None = Field(None, min_length=3, max_length=40, pattern=r"^[A-Za-z0-9_.]+$")


class SettingsOut(ORM):
    theme: Literal["light", "dark", "system"]
    language: str
    push_enabled: bool
    reminders_enabled: bool
    onboarding_completed: bool


class SettingsUpdate(BaseModel):
    theme: Literal["light", "dark", "system"] | None = None
    language: str | None = Field(None, min_length=2, max_length=8)
    push_enabled: bool | None = None
    reminders_enabled: bool | None = None
    onboarding_completed: bool | None = None


class InterestsSet(BaseModel):
    interest_ids: list[int] = []
    custom: list[Annotated[str, Field(min_length=2, max_length=40)]] = []  # "Don't see yours?"


class DeviceIn(BaseModel):
    token: str = Field(min_length=8, max_length=300)
    platform: Literal["ios", "android"]


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: ProfileOut


# ----------------------------------------------------------------------------- catalog
class CategoryIn(BaseModel):
    name: str = Field(min_length=2, max_length=40)
    emoji: str = Field("✨", max_length=8)
    sort_order: int = 0


class CategoryUpdate(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=40)
    emoji: str | None = Field(None, max_length=8)
    sort_order: int | None = None


class CategoryOut(ORM):
    id: int
    name: str
    emoji: str
    sort_order: int
    event_count: int = 0


class CategoryBrief(ORM):
    id: int
    name: str
    emoji: str


class ClubOut(BaseModel):
    id: int
    name: str
    emoji: str
    category: CategoryBrief | None
    member_count: int
    is_member: bool


# ----------------------------------------------------------------------------- events
class EventIn(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    category_id: int
    location_name: str = Field(min_length=2, max_length=200)
    latitude: float | None = Field(None, ge=-90, le=90)
    longitude: float | None = Field(None, ge=-180, le=180)
    starts_at: UTCDateTime
    ends_at: UTCDateTime | None = None
    description: str = Field(min_length=10, max_length=2000)
    cover_url: str | None = Field(None, max_length=500)
    price_cents: int = Field(0, ge=0, le=100_000)

    @model_validator(mode="after")
    def _check(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be provided together")
        if self.ends_at and self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at")
        self.title = self.title.strip()
        return self


class EventUpdate(BaseModel):
    title: str | None = Field(None, min_length=3, max_length=120)
    category_id: int | None = None
    location_name: str | None = Field(None, min_length=2, max_length=200)
    latitude: float | None = Field(None, ge=-90, le=90)
    longitude: float | None = Field(None, ge=-180, le=180)
    starts_at: UTCDateTime | None = None
    ends_at: UTCDateTime | None = None
    description: str | None = Field(None, min_length=10, max_length=2000)
    cover_url: str | None = Field(None, max_length=500)
    price_cents: int | None = Field(None, ge=0, le=100_000)


class EventOut(BaseModel):
    id: int
    title: str
    description: str
    category: CategoryBrief
    host: UserBrief
    location_name: str
    latitude: float | None
    longitude: float | None
    starts_at: UTCDateTime
    ends_at: UTCDateTime | None
    cover_url: str | None
    price_cents: int
    status: str
    interested_count: int
    is_interested: bool = False
    is_saved: bool = False
    is_host: bool = False
    distance_km: float | None = None
    reasons: list[str] = []


class AttendeeOut(BaseModel):
    user: UserBrief
    interested_at: UTCDateTime


class EventPersonOut(BaseModel):
    user: UserBrief
    role: Literal["organizer", "attendee"]  # per event: the host is the organizer, everyone else is an attendee


class InterestState(BaseModel):
    interested: bool
    interested_count: int


# ----------------------------------------------------------------------------- orders
class OrderIn(BaseModel):
    quantity: int = Field(1, ge=1, le=10)


class OrderOut(BaseModel):
    id: int
    order_number: str
    event: EventOut
    quantity: int
    unit_price_cents: int
    fee_cents: int
    total_cents: int
    status: str
    payment_method: str
    created_at: UTCDateTime
    ticket_code: str  # what the QR code encodes


# ----------------------------------------------------------------------------- messages / notifications
class MessageIn(BaseModel):
    recipient_id: int | None = None
    club_id: int | None = None
    body: str = Field(min_length=1, max_length=2000)

    @model_validator(mode="after")
    def _one_target(self):
        if (self.recipient_id is None) == (self.club_id is None):
            raise ValueError("provide exactly one of recipient_id or club_id")
        return self


class MessageOut(BaseModel):
    id: int
    sender: UserBrief
    body: str
    created_at: UTCDateTime
    mine: bool


class ConversationOut(BaseModel):
    kind: Literal["direct", "club"]
    id: int  # user id (direct) or club id (club)
    title: str
    avatar_url: str | None = None
    last_message: str
    last_at: UTCDateTime
    unread: bool


class NotificationOut(ORM):
    id: int
    kind: str
    text: str
    read: bool
    created_at: UTCDateTime
    actor: UserBrief | None = None
    event_id: int | None = None


class NotificationList(BaseModel):
    unread_count: int
    items: list[NotificationOut]


# ----------------------------------------------------------------------------- admin
class AdminUserOut(BaseModel):
    id: int
    email: str
    username: str
    display_name: str
    role: str
    is_active: bool
    created_at: UTCDateTime


class AdminEventUpdate(EventUpdate):
    status: Literal["pending", "active", "flagged", "cancelled", "removed"] | None = None
