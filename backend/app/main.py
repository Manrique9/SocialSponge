from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import update

from .config import settings
from .db import Base, SessionLocal, engine
from .models import User
from .routers import admin, auth, catalog, events, me, messages, orders
from .seed import seed


@asynccontextmanager
async def lifespan(app: FastAPI):
    # TODO: use migrations if we deploy this
    Base.metadata.create_all(engine)
    with SessionLocal() as db:  # "organizer" is now per-event, not an account role: clean up older databases
        db.execute(update(User).where(User.role == "organizer").values(role="attendee"))
        db.commit()
    if settings.auto_seed and settings.debug:
        with SessionLocal() as db:
            seed(db)
        print("Dev database ready")
    yield


app = FastAPI(title="SocialSponge API", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins.split(","), allow_methods=["*"],
                   allow_headers=["*"])

# Register each part of the API
app.include_router(auth.router)
app.include_router(me.router)
app.include_router(catalog.router)
app.include_router(events.router)
app.include_router(orders.router)
app.include_router(messages.router)
app.include_router(admin.router)


@app.get("/health", tags=["meta"])
def health():
    return {"ok": True}
