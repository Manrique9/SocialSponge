from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import schemas as s
from .geo import haversine_km
from .models import Event, EventInterest, Follow, Interest, Order, SavedEvent, User, UserInterest

ROLE_LABEL = {"admin": "Admin"}  # "Organizer" / "Attendee" are per-event roles, not account roles


def user_brief(u: User) -> s.UserBrief:
    return s.UserBrief(id=u.id, username=u.username, display_name=u.profile.display_name,
                       avatar_url=u.profile.avatar_url)


def profile_out(db: Session, u: User, viewer: User | None = None, *, private: bool = False) -> s.ProfileOut:
    interests = db.scalars(select(Interest).join(UserInterest).where(UserInterest.user_id == u.id)
                           .order_by(Interest.name)).all()
    events_count = db.scalar(select(func.count()).select_from(Event)
                             .where(Event.host_id == u.id, Event.status == "active")) or 0
    following = db.scalar(select(func.count()).select_from(Follow).where(Follow.follower_id == u.id)) or 0
    followers = db.scalar(select(func.count()).select_from(Follow).where(Follow.followee_id == u.id)) or 0
    is_following = None
    if viewer and viewer.id != u.id:
        is_following = db.get(Follow, (viewer.id, u.id)) is not None
    names = ", ".join(i.name for i in interests[:3])
    headline = ROLE_LABEL.get(u.role, "Member") + (f" • {names}" if names else "")
    return s.ProfileOut(
        id=u.id, email=u.email if private else None, username=u.username,
        display_name=u.profile.display_name, bio=u.profile.bio, avatar_url=u.profile.avatar_url,
        role=u.role, headline=headline, interests=[s.InterestOut.model_validate(i) for i in interests],
        events_count=events_count, following_count=following, followers_count=followers,
        is_following=is_following)


def serialize_events(db: Session, events: list[Event], viewer: User | None,
                     origin: tuple[float, float] | None = None,
                     reasons: dict[int, list[str]] | None = None) -> list[s.EventOut]:
    if not events:
        return []
    ids = [e.id for e in events]
    counts = dict(db.execute(select(EventInterest.event_id, func.count())
                             .where(EventInterest.event_id.in_(ids)).group_by(EventInterest.event_id)).all())
    mine: set[int] = set()
    saved: set[int] = set()
    if viewer:
        mine = set(db.scalars(select(EventInterest.event_id)
                              .where(EventInterest.user_id == viewer.id, EventInterest.event_id.in_(ids))))
        saved = set(db.scalars(select(SavedEvent.event_id)
                               .where(SavedEvent.user_id == viewer.id, SavedEvent.event_id.in_(ids))))
    out = []
    for e in events:
        dist = None
        if origin and e.latitude is not None and e.longitude is not None:
            dist = round(haversine_km(origin[0], origin[1], e.latitude, e.longitude), 2)
        out.append(s.EventOut(
            id=e.id, title=e.title, description=e.description,
            category=s.CategoryBrief.model_validate(e.category), host=user_brief(e.host),
            location_name=e.location_name, latitude=e.latitude, longitude=e.longitude,
            starts_at=e.starts_at, ends_at=e.ends_at, cover_url=e.cover_url, price_cents=e.price_cents,
            status=e.status, interested_count=counts.get(e.id, 0), is_interested=e.id in mine,
            is_saved=e.id in saved, is_host=bool(viewer and viewer.id == e.host_id),
            distance_km=dist, reasons=(reasons or {}).get(e.id, [])))
    return out


def order_out(db: Session, o: Order, viewer: User) -> s.OrderOut:
    ev = serialize_events(db, [o.event], viewer)[0]
    return s.OrderOut(id=o.id, order_number=o.order_number, event=ev, quantity=o.quantity,
                      unit_price_cents=o.unit_price_cents, fee_cents=o.fee_cents,
                      total_cents=o.total_cents, status=o.status, payment_method=o.payment_method,
                      created_at=o.created_at, ticket_code=f"socialsponge://ticket/{o.order_number}")
