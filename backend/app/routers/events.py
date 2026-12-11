from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.orm import Session

from .. import schemas as s
from ..config import settings
from ..db import get_db
from ..deps import get_current_user, optional_user
from ..errors import field_error
from ..geo import bounding_box, haversine_km
from ..models import Category, Event, EventInterest, SavedEvent, User, utcnow
from ..notify import notify_attendees_cancelled, notify_followers_new_event, push
from ..recommendations import recommend_events
from ..serializers import serialize_events, user_brief

router = APIRouter(prefix="/events", tags=["events"])


def _not_over(now: datetime):
    """Upcoming or still happening (no end time => assume 3h)."""
    return or_(Event.ends_at >= now, and_(Event.ends_at.is_(None), Event.starts_at >= now - timedelta(hours=3)))


def _like(q: str) -> str:
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


@router.get("", response_model=list[s.EventOut])
def list_events(
    q: str | None = None,
    category_id: list[int] = Query(default=[]),
    date_from: s.UTCDateTime | None = None,
    date_to: s.UTCDateTime | None = None,
    lat: float | None = Query(None, ge=-90, le=90),
    lng: float | None = Query(None, ge=-180, le=180),
    radius_km: float | None = Query(None, gt=0, le=500),
    include_past: bool = False,
    sort: Literal["date", "distance"] = "date",
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User | None = Depends(optional_user),
    db: Session = Depends(get_db),
):
    """Search + filter. Powers Dashboard, Search, Filter (category/date/distance), Near You and the
    Calendar's per-day list (pass date_from/date_to as local midnight-to-midnight in UTC)."""
    stmt = select(Event).where(Event.status == "active")
    if not include_past and not date_from and not date_to:
        stmt = stmt.where(_not_over(utcnow()))
    if q and q.strip():
        pat = _like(q.strip())
        stmt = stmt.where(or_(Event.title.ilike(pat, escape="\\"), Event.description.ilike(pat, escape="\\"),
                              Event.location_name.ilike(pat, escape="\\")))
    if category_id:
        stmt = stmt.where(Event.category_id.in_(category_id))
    if date_from:
        stmt = stmt.where(Event.starts_at >= date_from)
    if date_to:
        stmt = stmt.where(Event.starts_at < date_to)

    origin = (lat, lng) if lat is not None and lng is not None else None
    if origin and radius_km:
        a, b, c, d = bounding_box(lat, lng, radius_km)
        stmt = stmt.where(Event.latitude.between(a, b), Event.longitude.between(c, d))
    stmt = stmt.order_by(Event.starts_at, Event.id)

    if origin and (radius_km or sort == "distance"):
        # Exact distance in Python keeps this portable across SQLite/Postgres. Swap for PostGIS at scale.
        events = db.scalars(stmt.where(Event.latitude.is_not(None)).limit(500)).unique().all()
        dist = {e.id: haversine_km(lat, lng, e.latitude, e.longitude) for e in events}
        if radius_km:
            events = [e for e in events if dist[e.id] <= radius_km]
        if sort == "distance":
            events.sort(key=lambda e: dist[e.id])
        events = events[offset: offset + limit]
    else:
        events = db.scalars(stmt.limit(limit).offset(offset)).unique().all()
    return serialize_events(db, events, user, origin)


@router.get("/recommended", response_model=list[s.EventOut])
def recommended(limit: int = Query(10, ge=1, le=30), user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    """'Recommended for you' on the Dashboard: interests -> event matches."""
    ranked = recommend_events(db, user, limit)
    return serialize_events(db, [e for e, _, _ in ranked], user, reasons={e.id: r for e, _, r in ranked})


@router.get("/calendar/summary")
def calendar_summary(year: int = Query(ge=2000, le=2100), month: int = Query(ge=1, le=12),
                     tz_offset_minutes: int = Query(0, ge=-840, le=840), db: Session = Depends(get_db)):
    """Number of active events per local day, for the dots on the Calendar screen.
    tz_offset_minutes = device local time minus UTC (e.g. -240 for New York in summer)."""
    first = datetime(year, month, 1)
    nxt = datetime(year + (month == 12), month % 12 + 1, 1)
    off = timedelta(minutes=tz_offset_minutes)
    starts = db.scalars(select(Event.starts_at).where(Event.status == "active",
                                                      Event.starts_at >= first - off, Event.starts_at < nxt - off))
    days: dict[str, int] = {}
    for st in starts:
        key = (st + off).date().isoformat()
        days[key] = days.get(key, 0) + 1
    return {"year": year, "month": month, "days": days}


@router.post("", response_model=s.EventOut, status_code=201)
def create_event(body: s.EventIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.starts_at < utcnow() - timedelta(minutes=5):
        raise field_error("starts_at", "Start time must be in the future")
    if not db.get(Category, body.category_id):
        raise field_error("category_id", "Pick a valid category")
    needs_review = settings.require_event_approval and user.role != "admin"
    ev = Event(**body.model_dump(), host_id=user.id, status="pending" if needs_review else "active")
    db.add(ev)
    db.flush()
    if ev.status == "active":
        notify_followers_new_event(db, ev)
    db.commit()
    db.refresh(ev)
    return serialize_events(db, [ev], user)[0]


def _get_event(db: Session, event_id: int, user: User | None, *, manage: bool = False) -> Event:
    ev = db.get(Event, event_id)
    if not ev:
        raise HTTPException(404, "Event not found")
    is_admin = bool(user and user.role == "admin")
    is_owner = bool(user and (user.id == ev.host_id or is_admin))
    if ev.status == "removed" and not is_admin:
        raise HTTPException(404, "Event not found")
    if manage and not is_owner:
        raise HTTPException(403, "Only the host can change this event")
    if ev.status in ("pending", "flagged") and not is_owner:
        raise HTTPException(404, "Event not found")
    return ev


@router.get("/{event_id}", response_model=s.EventOut)
def get_event(event_id: int, user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    return serialize_events(db, [_get_event(db, event_id, user)], user)[0]


@router.patch("/{event_id}", response_model=s.EventOut)
def update_event(event_id: int, body: s.EventUpdate, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    ev = _get_event(db, event_id, user, manage=True)
    if ev.status in ("cancelled", "removed"):
        raise HTTPException(409, "This event can no longer be edited")
    data = body.model_dump(exclude_unset=True)
    for required in ("title", "location_name", "description", "starts_at", "category_id"):
        if required in data and data[required] is None:
            raise field_error(required, "This field is required")
    if "category_id" in data and not db.get(Category, data["category_id"]):
        raise field_error("category_id", "Pick a valid category")
    new_start, new_end = data.get("starts_at", ev.starts_at), data.get("ends_at", ev.ends_at)
    if new_end and new_end <= new_start:
        raise field_error("ends_at", "End time must be after the start time")
    lat, lng = data.get("latitude", ev.latitude), data.get("longitude", ev.longitude)
    if (lat is None) != (lng is None):
        raise field_error("latitude", "latitude and longitude must be set together")
    for k, v in data.items():
        setattr(ev, k, v)
    db.commit()
    db.refresh(ev)
    return serialize_events(db, [ev], user)[0]


@router.post("/{event_id}/cancel", response_model=s.EventOut)
def cancel_event(event_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ev = _get_event(db, event_id, user, manage=True)
    if ev.status != "cancelled":
        ev.status, ev.cancelled_at = "cancelled", utcnow()
        notify_attendees_cancelled(db, ev)
        db.commit()
        db.refresh(ev)
    return serialize_events(db, [ev], user)[0]


# ----- RSVP ("interested") + attendee list
def _interest_state(db: Session, event_id: int, user: User) -> s.InterestState:
    n = db.scalar(select(func.count()).select_from(EventInterest).where(EventInterest.event_id == event_id)) or 0
    return s.InterestState(interested=db.get(EventInterest, (event_id, user.id)) is not None, interested_count=n)


@router.post("/{event_id}/interest", response_model=s.InterestState)
def mark_interested(event_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ev = _get_event(db, event_id, user)
    if ev.status != "active":
        raise HTTPException(409, "This event isn't open for RSVPs")
    if not db.get(EventInterest, (event_id, user.id)):
        db.add(EventInterest(event_id=event_id, user_id=user.id))
        push(db, user_id=ev.host_id, actor_id=user.id, event_id=ev.id, kind="interest",
             text="is interested in your event")
        db.commit()
    return _interest_state(db, event_id, user)


@router.delete("/{event_id}/interest", response_model=s.InterestState)
def remove_interest(event_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.execute(delete(EventInterest).where(EventInterest.event_id == event_id, EventInterest.user_id == user.id))
    db.commit()
    return _interest_state(db, event_id, user)


@router.get("/{event_id}/attendees", response_model=list[s.AttendeeOut])
def attendees(event_id: int, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
              user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    _get_event(db, event_id, user)
    rows = db.execute(select(User, EventInterest.created_at).join(EventInterest, EventInterest.user_id == User.id)
                      .where(EventInterest.event_id == event_id, User.is_active)
                      .order_by(EventInterest.created_at.desc()).limit(limit).offset(offset)).unique().all()
    return [s.AttendeeOut(user=user_brief(u), interested_at=ts) for u, ts in rows]


# ----- save / unsave
@router.get("/{event_id}/people", response_model=list[s.EventPersonOut])
def event_people(event_id: int, user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    """Everyone connected to this event: the organizer (host) first, then the attendees."""
    ev = _get_event(db, event_id, user)
    guests = db.scalars(select(User).join(EventInterest, EventInterest.user_id == User.id)
                        .where(EventInterest.event_id == event_id, User.is_active, User.id != ev.host_id)
                        .order_by(EventInterest.created_at)).unique().all()
    return ([s.EventPersonOut(user=user_brief(ev.host), role="organizer")]
            + [s.EventPersonOut(user=user_brief(u), role="attendee") for u in guests])


@router.post("/{event_id}/save", status_code=204)
def save_event(event_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _get_event(db, event_id, user)
    if not db.get(SavedEvent, (user.id, event_id)):
        db.add(SavedEvent(user_id=user.id, event_id=event_id))
        db.commit()


@router.delete("/{event_id}/save", status_code=204)
def unsave_event(event_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.execute(delete(SavedEvent).where(SavedEvent.user_id == user.id, SavedEvent.event_id == event_id))
    db.commit()
