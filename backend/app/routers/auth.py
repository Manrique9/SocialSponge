import hmac
import re
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import mailer, schemas as s
from ..config import settings
from ..db import get_db
from ..errors import field_error
from ..models import PasswordReset, Profile, User, utcnow
from ..security import (create_access_token, create_refresh_token, decode_token, hash_code,
                        hash_password, new_reset_code, verify_password)
from ..serializers import profile_out

router = APIRouter(prefix="/auth", tags=["auth"])


def _tokens(db: Session, user: User) -> s.TokenOut:
    return s.TokenOut(access_token=create_access_token(user.id, user.token_version),
                      refresh_token=create_refresh_token(user.id, user.token_version),
                      user=profile_out(db, user, private=True))


def _unique_username(db: Session, base: str) -> str:
    base = re.sub(r"[^A-Za-z0-9_.]", "", base)[:30] or "user"
    name, n = base, 0
    while db.scalar(select(User.id).where(func.lower(User.username) == name.lower())):
        n += 1
        name = f"{base}{n}"
    return name


@router.post("/register", response_model=s.TokenOut, status_code=201)
def register(body: s.RegisterIn, db: Session = Depends(get_db)):
    email = body.email.lower()
    allowed = settings.email_domains
    if allowed and email.split("@")[-1] not in allowed:
        raise field_error("email", f"Please use your school email ({', '.join('@' + d for d in allowed)})")
    if db.scalar(select(User.id).where(User.email == email)):
        raise field_error("email", "An account with this email already exists", 409)
    if body.username and db.scalar(select(User.id).where(func.lower(User.username) == body.username.lower())):
        raise field_error("username", "That username is taken", 409)
    username = body.username or _unique_username(db, email.split("@")[0])
    user = User(email=email, username=username, password_hash=hash_password(body.password),
                referred_by=body.referral)
    user.profile = Profile(display_name=body.display_name or username)
    db.add(user)
    db.commit()
    return _tokens(db, user)


@router.post("/login", response_model=s.TokenOut)
def login(body: s.LoginIn, db: Session = Depends(get_db)):
    ident = body.identifier.strip().lower()
    user = db.scalar(select(User).where((func.lower(User.email) == ident) | (func.lower(User.username) == ident)))
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email/username or password")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account has been disabled. Contact support.")
    user.last_login_at = utcnow()
    db.commit()
    return _tokens(db, user)


@router.post("/refresh", response_model=s.TokenOut)
def refresh(body: s.RefreshIn, db: Session = Depends(get_db)):
    payload = decode_token(body.refresh_token, "refresh")
    user = db.get(User, int(payload["sub"])) if payload else None
    if not user or not user.is_active or user.token_version != payload.get("tv"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired, please log in again")
    return _tokens(db, user)


@router.post("/forgot-password", status_code=202)
def forgot_password(body: s.ForgotIn, db: Session = Depends(get_db)):
    """Always answers 202 so the endpoint can't be used to discover which emails have accounts."""
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if user and user.is_active:
        for old in db.scalars(select(PasswordReset).where(PasswordReset.user_id == user.id,
                                                          PasswordReset.used.is_(False))):
            old.used = True
        code = new_reset_code()
        db.add(PasswordReset(user_id=user.id, code_hash=hash_code(code),
                             expires_at=utcnow() + timedelta(minutes=settings.reset_code_minutes)))
        db.commit()
        mailer.send_email(user.email, "Your SocialSponge reset code",
                          f"Your password reset code is {code}. It expires in {settings.reset_code_minutes} minutes.")
    return {"ok": True}


@router.post("/reset-password")
def reset_password(body: s.ResetIn, db: Session = Depends(get_db)):
    bad = HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired code")
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not user:
        raise bad
    pr = db.scalar(select(PasswordReset).where(PasswordReset.user_id == user.id, PasswordReset.used.is_(False))
                   .order_by(PasswordReset.id.desc()))
    if not pr or pr.expires_at < utcnow() or pr.attempts >= 5:
        raise bad
    if not hmac.compare_digest(pr.code_hash, hash_code(body.code)):
        pr.attempts += 1
        db.commit()
        raise bad
    pr.used = True
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1  # signs the user out everywhere
    db.commit()
    return {"ok": True}
