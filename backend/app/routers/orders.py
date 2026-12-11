import secrets

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import payments, schemas as s
from ..config import settings
from ..db import get_db
from ..deps import get_current_user
from ..models import Event, EventInterest, Order, User, utcnow
from ..serializers import order_out

router = APIRouter(tags=["orders"])

_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I


def _order_number() -> str:
    return "SC-" + "".join(secrets.choice(_ALPHABET) for _ in range(6))


@router.post("/events/{event_id}/orders", response_model=s.OrderOut, status_code=201)
def create_order(event_id: int, body: s.OrderIn, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    """Buy (or claim, if free) tickets. Also marks the user as 'interested'."""
    ev = db.get(Event, event_id)
    if not ev or ev.status != "active":
        raise HTTPException(404, "Event not found")
    if ev.starts_at < utcnow():
        raise HTTPException(409, "This event has already started")
    unit = ev.price_cents
    fee = settings.service_fee_cents if unit > 0 else 0
    total = unit * body.quantity + fee
    result = payments.provider.charge(user_id=user.id, amount_cents=total, description=f"Ticket: {ev.title}")
    if not result.ok:
        raise HTTPException(402, "Payment failed")
    order = Order(order_number=_order_number(), user_id=user.id, event_id=ev.id, quantity=body.quantity,
                  unit_price_cents=unit, fee_cents=fee, total_cents=total, status="paid",
                  payment_method=result.method_label, payment_reference=result.reference)
    db.add(order)
    if not db.get(EventInterest, (ev.id, user.id)):
        db.add(EventInterest(event_id=ev.id, user_id=user.id))
    db.commit()
    db.refresh(order)
    return order_out(db, order, user)


@router.get("/orders/{order_id}", response_model=s.OrderOut)
def get_order(order_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    order = db.scalar(select(Order).where(Order.id == order_id, Order.user_id == user.id))
    if not order:
        raise HTTPException(404, "Order not found")
    return order_out(db, order, user)
