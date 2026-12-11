from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, or_, select, update
from sqlalchemy.orm import Session

from .. import schemas as s
from ..db import get_db
from ..deps import get_current_user
from ..models import Club, ClubMember, Message, Notification, User, utcnow
from ..serializers import user_brief

router = APIRouter(tags=["messages"])


def _msg_out(m: Message, me: User) -> s.MessageOut:
    return s.MessageOut(id=m.id, sender=user_brief(m.sender), body=m.body, created_at=m.created_at,
                        mine=m.sender_id == me.id)


@router.get("/messages/conversations", response_model=list[s.ConversationOut])
def conversations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    my_clubs = {c.id: c for c in db.scalars(select(Club).join(ClubMember).where(ClubMember.user_id == user.id))}
    msgs = db.scalars(select(Message).where(or_(Message.sender_id == user.id, Message.recipient_id == user.id,
                                                Message.club_id.in_(list(my_clubs) or [-1])))
                      .order_by(Message.id.desc()).limit(500)).unique().all()
    seen: dict[tuple, s.ConversationOut] = {}
    for m in msgs:  # newest first, so the first hit per thread is its last message
        if m.club_id:
            key = ("club", m.club_id)
            title, avatar, unread = my_clubs[m.club_id].name, None, False  # group read-state not tracked yet
        else:
            other = m.recipient_id if m.sender_id == user.id else m.sender_id
            key = ("direct", other)
            ou = db.get(User, other)
            title, avatar = ou.profile.display_name, ou.profile.avatar_url
            unread = m.recipient_id == user.id and m.read_at is None
        if key not in seen:
            seen[key] = s.ConversationOut(kind=key[0], id=key[1], title=title, avatar_url=avatar,
                                          last_message=m.body, last_at=m.created_at, unread=unread)
    return list(seen.values())


@router.get("/messages/direct/{other_id}", response_model=list[s.MessageOut])
def direct_thread(other_id: int, limit: int = Query(50, ge=1, le=200), user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    pair = or_(and_(Message.sender_id == user.id, Message.recipient_id == other_id),
               and_(Message.sender_id == other_id, Message.recipient_id == user.id))
    msgs = db.scalars(select(Message).where(pair).order_by(Message.id.desc()).limit(limit)).unique().all()
    db.execute(update(Message).where(Message.sender_id == other_id, Message.recipient_id == user.id,
                                     Message.read_at.is_(None)).values(read_at=utcnow()))
    db.commit()
    return [_msg_out(m, user) for m in reversed(msgs)]


@router.get("/messages/club/{club_id}", response_model=list[s.MessageOut])
def club_thread(club_id: int, limit: int = Query(50, ge=1, le=200), user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    if not db.get(ClubMember, (club_id, user.id)):
        raise HTTPException(403, "Join this club to read its chat")
    msgs = db.scalars(select(Message).where(Message.club_id == club_id).order_by(Message.id.desc())
                      .limit(limit)).unique().all()
    return [_msg_out(m, user) for m in reversed(msgs)]


@router.post("/messages", response_model=s.MessageOut, status_code=201)
def send_message(body: s.MessageIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.club_id:
        if not db.get(ClubMember, (body.club_id, user.id)):
            raise HTTPException(403, "Join this club to post in its chat")
    else:
        target = db.get(User, body.recipient_id)
        if not target or not target.is_active or target.id == user.id:
            raise HTTPException(404, "Recipient not found")
    m = Message(sender_id=user.id, recipient_id=body.recipient_id, club_id=body.club_id, body=body.body.strip())
    db.add(m)
    db.commit()
    db.refresh(m)
    return _msg_out(m, user)


# ----- in-app notifications (bell icon)
@router.get("/notifications", response_model=s.NotificationList)
def notifications(limit: int = Query(30, ge=1, le=100), user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    rows = db.scalars(select(Notification).where(Notification.user_id == user.id)
                      .order_by(Notification.id.desc()).limit(limit)).all()
    unread = sum(1 for n in rows if not n.read)
    actor_ids = {n.actor_id for n in rows if n.actor_id}
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_(actor_ids))).unique()} if actor_ids else {}
    items = [s.NotificationOut(id=n.id, kind=n.kind, text=n.text, read=n.read, created_at=n.created_at,
                               event_id=n.event_id,
                               actor=user_brief(users[n.actor_id]) if n.actor_id in users else None)
             for n in rows]
    return s.NotificationList(unread_count=unread, items=items)


@router.post("/notifications/read-all", status_code=204)
def read_all(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.execute(update(Notification).where(Notification.user_id == user.id, Notification.read.is_(False))
               .values(read=True))
    db.commit()
