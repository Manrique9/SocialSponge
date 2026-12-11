from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import schemas as s
from ..db import get_db
from ..deps import get_current_user, optional_user
from ..models import Category, Club, ClubMember, Event, Interest, User

router = APIRouter(tags=["catalog"])


def categories_with_counts(db: Session) -> list[s.CategoryOut]:
    counts = dict(db.execute(select(Event.category_id, func.count()).where(Event.status == "active")
                             .group_by(Event.category_id)).all())
    cats = db.scalars(select(Category).order_by(Category.sort_order, Category.name)).all()
    return [s.CategoryOut(id=c.id, name=c.name, emoji=c.emoji, sort_order=c.sort_order,
                          event_count=counts.get(c.id, 0)) for c in cats]


@router.get("/categories", response_model=list[s.CategoryOut])
def list_categories(db: Session = Depends(get_db)):
    return categories_with_counts(db)


@router.get("/interests", response_model=list[s.InterestOut])
def list_interests(db: Session = Depends(get_db)):
    """Preset hobbies for onboarding (user-typed ones are excluded)."""
    return db.scalars(select(Interest).where(Interest.is_custom.is_(False)).order_by(Interest.id)).all()


def _club_out(db: Session, clubs: list[Club], user: User | None) -> list[s.ClubOut]:
    counts = dict(db.execute(select(ClubMember.club_id, func.count()).group_by(ClubMember.club_id)).all())
    mine = set(db.scalars(select(ClubMember.club_id).where(ClubMember.user_id == user.id))) if user else set()
    cats = {c.id: c for c in db.scalars(select(Category))}
    return [s.ClubOut(id=c.id, name=c.name, emoji=c.emoji, member_count=counts.get(c.id, 0), is_member=c.id in mine,
                      category=s.CategoryBrief.model_validate(cats[c.category_id]) if c.category_id in cats else None)
            for c in clubs]


@router.get("/clubs", response_model=list[s.ClubOut])
def list_clubs(category_id: int | None = None, user: User | None = Depends(optional_user),
               db: Session = Depends(get_db)):
    stmt = select(Club).order_by(Club.name)
    if category_id:
        stmt = stmt.where(Club.category_id == category_id)
    return _club_out(db, db.scalars(stmt).all(), user)


@router.post("/clubs/{club_id}/join", response_model=s.ClubOut)
def join_club(club_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    club = db.get(Club, club_id)
    if not club:
        raise HTTPException(404, "Club not found")
    if not db.get(ClubMember, (club_id, user.id)):
        db.add(ClubMember(club_id=club_id, user_id=user.id))
        db.commit()
    return _club_out(db, [club], user)[0]


@router.delete("/clubs/{club_id}/join", response_model=s.ClubOut)
def leave_club(club_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    club = db.get(Club, club_id)
    if not club:
        raise HTTPException(404, "Club not found")
    m = db.get(ClubMember, (club_id, user.id))
    if m:
        db.delete(m)
        db.commit()
    return _club_out(db, [club], user)[0]
