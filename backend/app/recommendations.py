"""Interests -> event matches.

Scoring (higher = better), all explainable via `reasons` so the UI can say why:
  +3.0     event category is mapped from one of the user's interests
  +2.0     an interest name appears in the title/description (max 2 hits), which catches custom hobbies
  +1.0     host is followed by the user
  +0..1.5  popularity (log of RSVP count)
  +1.0/0.5 starts within 7 / 14 days
Excluded: past, non-active events, events the user hosts, events they already RSVP'd to.
With no interests the list falls back to popular + soon, so a new user's feed is never empty."""
import math
import re
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import Event, EventInterest, Follow, Interest, User, UserInterest, utcnow


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def recommend_events(db: Session, user: User, limit: int = 10,
                     now: datetime | None = None) -> list[tuple[Event, float, list[str]]]:
    now = now or utcnow()
    interests = db.scalars(select(Interest).join(UserInterest).where(UserInterest.user_id == user.id)).all()
    # Match categories with the interests the user picked.
    cat_to_interest = {}
    for interest in interests:
        if interest.category_id:
            cat_to_interest[interest.category_id] = interest
    followed = set(db.scalars(select(Follow.followee_id).where(Follow.follower_id == user.id)))
    rsvped = set(db.scalars(select(EventInterest.event_id).where(EventInterest.user_id == user.id)))

    candidates = db.scalars(
        select(Event).where(Event.status == "active", Event.starts_at >= now, Event.host_id != user.id)
        .order_by(Event.starts_at).limit(500)
    ).unique().all()
    available = []
    for e in candidates:
        if e.id not in rsvped:
            available.append(e)
    candidates = available
    if not candidates:
        return []

    counts = dict(db.execute(
        select(EventInterest.event_id, func.count()).where(EventInterest.event_id.in_([e.id for e in candidates]))
        .group_by(EventInterest.event_id)).all())

    scored = []
    for e in candidates:
        score = 0.0
        reasons = []
        if e.category_id in cat_to_interest:
            score += 3.0
            reasons.append(f"Because you like {cat_to_interest[e.category_id].name}")
        words = _words(f"{e.title} {e.description}")
        hits = []
        for i in interests:
            if i.name.lower() in words or i.name.lower() in e.title.lower():
                hits.append(i)
        for i in hits[:2]:
            if cat_to_interest.get(e.category_id) is not i:
                score += 2.0
                reasons.append(f"Mentions {i.name}")
        if e.host_id in followed:
            score += 1.0
            reasons.append("From someone you follow")
        pop = counts.get(e.id, 0)
        score += min(1.5, math.log1p(pop) * 0.5)
        if pop >= 10:
            reasons.append("Popular right now")
        delta = e.starts_at - now
        if delta <= timedelta(days=7):
            score += 1.0
        elif delta <= timedelta(days=14):
            score += 0.5
        scored.append((e, score, reasons))

    scored.sort(key=lambda t: (-t[1], t[0].starts_at))
    return scored[:limit]
