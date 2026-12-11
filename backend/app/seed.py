"""Seed reference data (categories, interests, clubs) and, in debug, demo users + events.

    python -m app.seed --lat 33.2148 --lng -97.1331      # put demo events around *your* location

Idempotent: does nothing if categories already exist."""
import argparse
import os
import random
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .db import Base, SessionLocal, engine
from .models import (Category, Club, ClubMember, Event, EventInterest, Follow, Interest, Profile, User,
                     UserInterest, utcnow)
from .security import hash_password

CATEGORIES = [("Academic", "🎓"), ("Social", "🎉"), ("Sports", "🏀"), ("Entertainment", "🎭"), ("Clubs", "♟"),
              ("Art & Design", "🎨"), ("Music", "🎵"), ("Gaming", "🎮"), ("Outdoors", "🧗"), ("Tech", "💻"),
              ("Wellness", "🧘"), ("Food", "🍳")]

# (name, emoji, category): the onboarding chips from the Figma file
INTERESTS = [("Art", "🎨", "Art & Design"), ("Sports", "⚽", "Sports"), ("Gaming", "🎮", "Gaming"),
             ("Books", "📚", "Academic"), ("Music", "🎵", "Music"), ("Cooking", "🍳", "Food"),
             ("Photo", "📷", "Art & Design"), ("Outdoors", "🧗", "Outdoors"), ("Tech", "💻", "Tech"),
             ("Theater", "🎭", "Entertainment"), ("Chess", "♟️", "Clubs"), ("Wellness", "🧘", "Wellness")]

CLUBS = [("Watercolor Society", "🎨", "Art & Design"), ("Chess Club", "♟️", "Clubs"),
         ("Pickup Soccer Crew", "⚽", "Sports"), ("Smash & Catan Regulars", "🎮", "Gaming"),
         ("Disposable Camera Club", "📷", "Art & Design")]

# (title, category, days_from_now, hour_utc, location, dlat, dlng, price_cents, description)
EVENTS = [
    ("Watercolor Meetup", "Art & Design", 2, 18, "Union, Room 204", 0.0012, 0.0010, 0,
     "Come paint with us after class! We have paper, paint and a few extra brushes if you need them."),
    ("Pickup Soccer", "Sports", 3, 20, "North Field", -0.0020, 0.0030, 0,
     "Anyone can join. Bring water and a light and dark shirt so we can split up teams."),
    ("Chess Night (All Levels)", "Clubs", 6, 22, "Willis Library, 2nd floor", 0.0030, -0.0020, 0,
     "Meet upstairs at Willis for a few games. Beginners are welcome and we have extra boards."),
    ("Board Games and Pizza", "Gaming", 8, 22, "Union, 3rd floor lounge", 0.0005, -0.0008, 0,
     "We have Catan and Codenames, but feel free to bring another game. Planning to order pizza around 7."),
    ("Sunset Photo Walk", "Art & Design", 9, 14, "Fry Street", -0.0010, -0.0015, 0,
     "Meet on Fry Street and walk around taking pictures. No camera needed, your phone works fine."),
    ("Track Meetup", "Sports", 0, 0, "Apogee track", -0.0030, 0.0005, 0,
     "A few of us are heading to the track for a workout. Run or jog at your own pace."),
    ("Late Night Trivia", "Social", 5, 23, "The Square, back room", 0.0018, 0.0022, 500,
     "Bring a team of up to five or join one when you get there. There are prizes for the top three teams."),
    ("Watercolor Basics Workshop", "Art & Design", 16, 15, "Art Building Studio 2", 0.0025, 0.0012, 1500,
     "We will go over some basic watercolor techniques for about two hours. Supplies are included in the $15."),
    ("Open Mic Night", "Music", 7, 23, "Fry Street, back patio", -0.0006, 0.0017, 0,
     "Sign up when you arrive if you want to perform. Each person gets about 10 minutes."),
    ("Python Study Group", "Tech", 4, 21, "Discovery Park B185", 0.0009, -0.0027, 0,
     "Bring your laptop and whatever Python assignment you are working on. We can help each other figure things out."),
]


def seed(db: Session, lat: float = 33.2148, lng: float = -97.1331, demo: bool = True) -> None:
    if db.scalar(select(func.count(Category.id))):
        return
    cats = {n: Category(name=n, emoji=e, sort_order=i) for i, (n, e) in enumerate(CATEGORIES)}
    db.add_all(cats.values())
    db.flush()
    db.add_all(Interest(name=n, emoji=e, category_id=cats[c].id) for n, e, c in INTERESTS)
    clubs = [Club(name=n, emoji=e, category_id=cats[c].id) for n, e, c in CLUBS]
    db.add_all(clubs)
    db.flush()
    if demo:
        _seed_demo(db, cats, clubs, lat, lng)
    db.commit()


def _user(db: Session, email: str, name: str, role: str, password: str) -> User:
    u = User(email=email, username=email.split("@")[0], password_hash=hash_password(password), role=role)
    u.profile = Profile(display_name=name, onboarding_completed=True)
    db.add(u)
    db.flush()
    return u


def _seed_demo(db: Session, cats: dict, clubs: list, lat: float, lng: float) -> None:
    admin_pw = os.getenv("SC_ADMIN_PASSWORD", "admin12345")
    admin = _user(db, "admin@socialsponge.app", "Admin", "admin", admin_pw)
    people = [_user(db, f"{n.split()[0].lower()}@my.unt.edu", n, "attendee", "unt123")
              for n in ["Cody S", "David A", "Conrad W", "Kevin M"]]
    rng = random.Random(7)
    print("Demo users created:", len(people))  # helpful when testing the seed script
    interests = {i.name: i for i in db.scalars(select(Interest))}
    for p, names in zip(people, [["Photo", "Chess", "Art"], ["Art", "Books"], ["Sports"], ["Gaming", "Music"]]):
        db.add_all(UserInterest(user_id=p.id, interest_id=interests[n].id) for n in names)
    now = utcnow()
    for i, (title, cat, days, hour, loc, dlat, dlng, price, desc) in enumerate(EVENTS):
        start = (now + timedelta(days=days)).replace(hour=hour, minute=0, second=0, microsecond=0)
        if days == 0:
            start = now - timedelta(minutes=20)  # "Happening now"
        elif start <= now:
            start += timedelta(days=1)
        ev = Event(title=title, description=desc, category_id=cats[cat].id, host_id=people[i % len(people)].id,
                   location_name=loc, latitude=lat + dlat * 4, longitude=lng + dlng * 4, starts_at=start,
                   ends_at=start + timedelta(hours=2), price_cents=price, status="active")
        db.add(ev)
        db.flush()
        for p in rng.sample(people + [admin], k=rng.randint(2, len(people) + 1)):
            if p.id != ev.host_id:
                db.add(EventInterest(event_id=ev.id, user_id=p.id))
    # one more regular, immediately published event
    db.add(Event(title="Sunrise Yoga", description="Meet at Library Mall for some easy morning yoga. Bring a mat or towel if you have one.",
                 category_id=cats["Wellness"].id, host_id=people[3].id, location_name="Library Mall",
                 latitude=lat - 0.002, longitude=lng - 0.001, starts_at=now + timedelta(days=10, hours=3),
                 status="active"))
    for c, p in zip(clubs, people + [people[0]]):
        db.add(ClubMember(club_id=c.id, user_id=p.id))
    db.add(Follow(follower_id=people[1].id, followee_id=people[0].id))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--lat", type=float, default=33.2148)
    ap.add_argument("--lng", type=float, default=-97.1331)
    ap.add_argument("--no-demo", action="store_true", help="only categories/interests/clubs")
    a = ap.parse_args()
    Base.metadata.create_all(engine)
    with SessionLocal() as session:
        seed(session, a.lat, a.lng, demo=not a.no_demo)
    print("seeded.")
