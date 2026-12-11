from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from .. import schemas as s
from ..db import get_db
from ..deps import require_admin
from ..errors import field_error
from ..models import Category, Event, User
from ..notify import notify_attendees_cancelled, notify_followers_new_event, push
from ..routers.catalog import categories_with_counts
from ..serializers import serialize_events

router = APIRouter(prefix="/admin", tags=["admin"])


# ----- users
def _user_row(u: User) -> s.AdminUserOut:
    return s.AdminUserOut(id=u.id, email=u.email, username=u.username, display_name=u.profile.display_name,
                          role=u.role, is_active=u.is_active, created_at=u.created_at)


@router.get("/users", response_model=list[s.AdminUserOut])
def list_users(q: str | None = None, limit: int = Query(50, le=200), offset: int = 0,
               _: User = Depends(require_admin), db: Session = Depends(get_db)):
    stmt = select(User).order_by(User.id)
    if q:
        pat = f"%{q.lower()}%"
        stmt = stmt.where(or_(func.lower(User.email).like(pat), func.lower(User.username).like(pat)))
    return [_user_row(u) for u in db.scalars(stmt.limit(limit).offset(offset)).unique()]


def _target(db: Session, admin: User, user_id: int) -> User:
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "User not found")
    if u.id == admin.id:
        raise HTTPException(409, "You can't do that to your own account")
    return u


@router.post("/users/{user_id}/disable", response_model=s.AdminUserOut)
def disable_user(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = _target(db, admin, user_id)
    u.is_active = False
    u.token_version += 1  # kills existing sessions immediately
    db.commit()
    return _user_row(u)


@router.post("/users/{user_id}/enable", response_model=s.AdminUserOut)
def enable_user(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = _target(db, admin, user_id)
    u.is_active = True
    db.commit()
    return _user_row(u)


@router.delete("/users/{user_id}", status_code=204)
def remove_user(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    db.delete(_target(db, admin, user_id))
    db.commit()


# ----- categories
@router.get("/categories", response_model=list[s.CategoryOut])
def admin_categories(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    return categories_with_counts(db)


@router.post("/categories", response_model=s.CategoryOut, status_code=201)
def add_category(body: s.CategoryIn, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.scalar(select(Category.id).where(func.lower(Category.name) == body.name.lower())):
        raise field_error("name", "That category already exists", 409)
    c = Category(**body.model_dump())
    db.add(c)
    db.commit()
    return s.CategoryOut(id=c.id, name=c.name, emoji=c.emoji, sort_order=c.sort_order, event_count=0)


@router.patch("/categories/{cat_id}", response_model=s.CategoryOut)
def edit_category(cat_id: int, body: s.CategoryUpdate, _: User = Depends(require_admin),
                  db: Session = Depends(get_db)):
    c = db.get(Category, cat_id)
    if not c:
        raise HTTPException(404, "Category not found")
    data = body.model_dump(exclude_unset=True)
    if "name" in data and db.scalar(select(Category.id).where(func.lower(Category.name) == data["name"].lower(),
                                                              Category.id != cat_id)):
        raise field_error("name", "That category already exists", 409)
    for k, v in data.items():
        setattr(c, k, v)
    db.commit()
    return next(x for x in categories_with_counts(db) if x.id == cat_id)


@router.delete("/categories/{cat_id}", status_code=204)
def delete_category(cat_id: int, reassign_to: int | None = None, _: User = Depends(require_admin),
                    db: Session = Depends(get_db)):
    """Events need a category. If any exist, pass ?reassign_to=<other category id> to move them first."""
    c = db.get(Category, cat_id)
    if not c:
        raise HTTPException(404, "Category not found")
    n = db.scalar(select(func.count()).select_from(Event).where(Event.category_id == cat_id)) or 0
    if n:
        if not reassign_to or reassign_to == cat_id or not db.get(Category, reassign_to):
            raise HTTPException(409, f"{n} event(s) use this category. Pass reassign_to=<category id> to move them.")
        db.execute(update(Event).where(Event.category_id == cat_id).values(category_id=reassign_to))
    db.delete(c)
    db.commit()


# ----- events moderation
@router.get("/events", response_model=list[s.EventOut])
def admin_events(status: str | None = Query(None, pattern="^(pending|active|flagged|cancelled|removed)$"),
                 q: str | None = None, limit: int = Query(50, le=200), offset: int = 0,
                 admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    stmt = select(Event).order_by(Event.status == "pending", Event.starts_at.desc())
    if status:
        stmt = stmt.where(Event.status == status)
    if q:
        stmt = stmt.where(Event.title.ilike(f"%{q}%"))
    return serialize_events(db, db.scalars(stmt.limit(limit).offset(offset)).unique().all(), admin)


def _ev(db: Session, event_id: int) -> Event:
    ev = db.get(Event, event_id)
    if not ev:
        raise HTTPException(404, "Event not found")
    return ev


@router.post("/events/{event_id}/approve", response_model=s.EventOut)
def approve_event(event_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    ev = _ev(db, event_id)
    was = ev.status
    ev.status = "active"
    if was == "pending":
        notify_followers_new_event(db, ev)
        push(db, user_id=ev.host_id, kind="approved", event_id=ev.id, text=f'Your event "{ev.title}" was approved')
    db.commit()
    return serialize_events(db, [ev], admin)[0]


@router.post("/events/{event_id}/flag", response_model=s.EventOut)
def flag_event(event_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    ev = _ev(db, event_id)
    ev.status = "flagged"
    db.commit()
    return serialize_events(db, [ev], admin)[0]


@router.patch("/events/{event_id}", response_model=s.EventOut)
def admin_edit_event(event_id: int, body: s.AdminEventUpdate, admin: User = Depends(require_admin),
                     db: Session = Depends(get_db)):
    ev = _ev(db, event_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(ev, k, v)
    if ev.ends_at and ev.ends_at <= ev.starts_at:
        db.rollback()
        raise field_error("ends_at", "End time must be after the start time")
    db.commit()
    return serialize_events(db, [ev], admin)[0]


@router.delete("/events/{event_id}", status_code=204)
def remove_event(event_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Soft-remove: hidden from everyone, kept in the DB for audit."""
    ev = _ev(db, event_id)
    if ev.status != "removed":
        notify_attendees_cancelled(db, ev)
        ev.status = "removed"
        db.commit()
