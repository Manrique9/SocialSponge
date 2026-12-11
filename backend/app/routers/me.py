from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .. import schemas as s
from ..db import get_db
from ..deps import get_current_user, optional_user
from ..errors import field_error
from ..models import (DeviceToken, Event, EventInterest, Follow, Interest, Order, SavedEvent, User,
                      UserInterest, utcnow)
from ..security import hash_password, verify_password
from ..serializers import order_out, profile_out, serialize_events

router = APIRouter(tags=["me"])


@router.get("/me", response_model=s.ProfileOut)
def get_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return profile_out(db, user, private=True)


@router.patch("/me", response_model=s.ProfileOut)
def update_me(body: s.ProfileUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = body.model_dump(exclude_unset=True)
    new_name = data.pop("username", None)
    if new_name and new_name.lower() != user.username.lower():
        if db.scalar(select(User.id).where(func.lower(User.username) == new_name.lower())):
            raise field_error("username", "That username is taken", 409)
        user.username = new_name
    for k, v in data.items():
        setattr(user.profile, k, v)
    db.commit()
    return profile_out(db, user, private=True)


@router.get("/me/settings", response_model=s.SettingsOut)
def get_settings(user: User = Depends(get_current_user)):
    return user.profile


@router.patch("/me/settings", response_model=s.SettingsOut)
def update_settings(body: s.SettingsUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(user.profile, k, v)
    db.commit()
    return user.profile


@router.post("/me/change-password")
def change_password(body: s.ChangePasswordIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise field_error("current_password", "Current password is incorrect", 400)
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1
    db.commit()
    return {"ok": True}


@router.delete("/me", status_code=204)
def delete_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """In-app account deletion (required by the App Store / Play Store)."""
    if user.role == "admin":
        admins = db.scalar(select(func.count()).select_from(User).where(User.role == "admin", User.is_active)) or 0
        if admins <= 1:
            raise HTTPException(409, "You are the only admin")
    db.delete(user)
    db.commit()


# ----- interests
@router.get("/me/interests", response_model=list[s.InterestOut])
def my_interests(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(select(Interest).join(UserInterest).where(UserInterest.user_id == user.id)
                      .order_by(Interest.name)).all()


@router.put("/me/interests", response_model=list[s.InterestOut])
def set_my_interests(body: s.InterestsSet, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Replace the user's interests. Used by onboarding and by Settings -> Edit interests."""
    ids = set(body.interest_ids)
    found = set(db.scalars(select(Interest.id).where(Interest.id.in_(ids)))) if ids else set()
    if ids - found:
        raise HTTPException(422, f"Unknown interest ids: {sorted(ids - found)}")
    for name in body.custom:  # "Don't see yours?" free-text hobbies
        name = name.strip()
        existing = db.scalar(select(Interest).where(func.lower(Interest.name) == name.lower()))
        if not existing:
            existing = Interest(name=name, emoji="✨", is_custom=True)
            db.add(existing)
            db.flush()
        found.add(existing.id)
    db.execute(delete(UserInterest).where(UserInterest.user_id == user.id))
    db.add_all(UserInterest(user_id=user.id, interest_id=i) for i in found)
    db.commit()
    return my_interests(user, db)


# ----- devices (push toggle)
@router.post("/me/devices", status_code=204)
def register_device(body: s.DeviceIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    dev = db.get(DeviceToken, body.token)
    if dev:
        dev.user_id, dev.platform = user.id, body.platform
    else:
        db.add(DeviceToken(token=body.token, user_id=user.id, platform=body.platform))
    db.commit()


@router.delete("/me/devices/{token}", status_code=204)
def unregister_device(token: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.execute(delete(DeviceToken).where(DeviceToken.token == token, DeviceToken.user_id == user.id))
    db.commit()


# ----- my events / saved / orders
@router.get("/me/events", response_model=list[s.EventOut])
def my_events(role: str = Query("going", pattern="^(going|hosting)$"), include_past: bool = False,
              user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if role == "hosting":  # hosts also see their pending / cancelled events
        stmt = select(Event).where(Event.host_id == user.id, Event.status != "removed")
    else:
        stmt = select(Event).join(EventInterest).where(EventInterest.user_id == user.id, Event.status == "active")
    if not include_past:
        stmt = stmt.where(Event.starts_at >= utcnow())
    return serialize_events(db, db.scalars(stmt.order_by(Event.starts_at)).unique().all(), user)


@router.get("/me/saved", response_model=list[s.EventOut])
def my_saved(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = (select(Event).join(SavedEvent).where(SavedEvent.user_id == user.id,
                                                 Event.status.in_(["active", "cancelled"]))
            .order_by(Event.starts_at))
    return serialize_events(db, db.scalars(stmt).unique().all(), user)


@router.get("/me/orders", response_model=list[s.OrderOut])
def my_orders(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    orders = db.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.id.desc())).unique().all()
    return [order_out(db, o, user) for o in orders]


# ----- public profiles / follow
@router.get("/users/search", response_model=list[s.UserBrief])
def search_users(q: str = Query(min_length=2, max_length=40), user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    """Find people by username or display name (powers Messages -> Add contacts)."""
    from ..models import Profile
    pat = f"%{q.lower().replace('%', '').replace('_', '')}%"
    rows = db.scalars(select(User).join(Profile).where(
        User.is_active, User.id != user.id,
        func.lower(User.username).like(pat) | func.lower(Profile.display_name).like(pat))
        .order_by(User.username).limit(20)).unique().all()
    from ..serializers import user_brief
    return [user_brief(u) for u in rows]


@router.get("/users/{user_id}", response_model=s.ProfileOut)
def get_user(user_id: int, viewer: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u or not u.is_active:
        raise HTTPException(404, "User not found")
    return profile_out(db, u, viewer)


@router.post("/users/{user_id}/follow", status_code=204)
def follow(user_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if not target or not target.is_active or target.id == user.id:
        raise HTTPException(404, "User not found")
    if not db.get(Follow, (user.id, user_id)):
        db.add(Follow(follower_id=user.id, followee_id=user_id))
        db.commit()


@router.delete("/users/{user_id}/follow", status_code=204)
def unfollow(user_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.execute(delete(Follow).where(Follow.follower_id == user.id, Follow.followee_id == user_id))
    db.commit()


def _connections(db: Session, user_id: int, kind: str, limit: int, offset: int) -> list[s.UserBrief]:
    from ..serializers import user_brief
    target = db.get(User, user_id)
    if not target or not target.is_active:
        raise HTTPException(404, "User not found")
    # followers: rows where the target is followed -> list the follower_ids; following is the reverse
    mine, other = (Follow.followee_id, Follow.follower_id) if kind == "followers" else (Follow.follower_id, Follow.followee_id)
    rows = db.scalars(select(User).join(Follow, other == User.id).where(mine == user_id, User.is_active)
                      .order_by(Follow.created_at.desc()).limit(limit).offset(offset)).unique().all()
    return [user_brief(u) for u in rows]


@router.get("/users/{user_id}/followers", response_model=list[s.UserBrief])
def followers(user_id: int, limit: int = Query(100, ge=1, le=200), offset: int = Query(0, ge=0),
              _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _connections(db, user_id, "followers", limit, offset)


@router.get("/users/{user_id}/following", response_model=list[s.UserBrief])
def following(user_id: int, limit: int = Query(100, ge=1, le=200), offset: int = Query(0, ge=0),
              _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _connections(db, user_id, "following", limit, offset)
