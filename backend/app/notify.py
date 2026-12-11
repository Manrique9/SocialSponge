from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Event, EventInterest, Follow, Notification


def push(db: Session, *, user_id: int, kind: str, text: str, actor_id: int | None = None,
         event_id: int | None = None) -> None:
    """Create an in-app notification.

    Hook for real push: look up DeviceToken rows for user_id, check Profile.push_enabled /
    reminders_enabled, and send through FCM / APNs here."""
    if user_id == actor_id:
        return
    notification = Notification(user_id=user_id, actor_id=actor_id, event_id=event_id, kind=kind, text=text)
    db.add(notification)


def notify_followers_new_event(db: Session, event: Event) -> None:
    for fid in db.scalars(select(Follow.follower_id).where(Follow.followee_id == event.host_id)):
        push(db, user_id=fid, kind="new_event", actor_id=event.host_id, event_id=event.id,
             text="is hosting a new event")


def notify_attendees_cancelled(db: Session, event: Event) -> None:
    for uid in db.scalars(select(EventInterest.user_id).where(EventInterest.event_id == event.id)):
        push(db, user_id=uid, kind="cancelled", event_id=event.id, actor_id=event.host_id,
             text=f"{event.title} was cancelled")
