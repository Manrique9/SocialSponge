from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import mailer
from app.db import Base, get_db, make_engine
from app.main import app
from app.seed import seed

LAT, LNG = 33.2148, -97.1331


@pytest.fixture(autouse=True)
def fast_hashing(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "bcrypt_rounds", 4)


@pytest.fixture()
def client():
    engine = make_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with Session() as db:
        seed(db, LAT, LNG)

    def override():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override
    mailer.outbox.clear()
    yield TestClient(app)  # not used as a context manager on purpose: skips the real-DB lifespan
    app.dependency_overrides.clear()


def iso(days=0, hours=0) -> str:
    return (datetime.now(UTC) + timedelta(days=days, hours=hours)).isoformat().replace("+00:00", "Z")


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def signup(client, email="kevin.test@my.unt.edu", password="hunter22!", **extra) -> dict:
    r = client.post("/auth/register", json={"email": email, "password": password, "display_name": "Kevin M", **extra})
    assert r.status_code == 201, r.text
    return r.json()


def login(client, identifier, password) -> dict:
    r = client.post("/auth/login", json={"identifier": identifier, "password": password})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture()
def user(client):
    return auth(signup(client)["access_token"])


@pytest.fixture()
def admin(client):
    return auth(login(client, "admin@socialsponge.app", "admin12345")["access_token"])


def valid_event(cid: int, **over) -> dict:
    body = dict(title="Sketch Night", category_id=cid, location_name="Room 12",
                latitude=LAT, longitude=LNG, starts_at=iso(days=4), ends_at=iso(days=4, hours=2),
                description="Bring a sketchbook and a pencil, we supply the snacks.")
    body.update(over)
    return body
