from datetime import UTC, datetime, timedelta

from app import mailer
from .conftest import LAT, LNG, auth, iso, login, signup, valid_event


def cat_id(client, name):
    return next(c["id"] for c in client.get("/categories").json() if c["name"] == name)


# ------------------------------------------------------------------ auth
def test_register_login_refresh(client):
    t = signup(client, "conrad.test@my.unt.edu", display_name="Conrad W")
    assert t["user"]["display_name"] == "Conrad W" and t["user"]["email"] == "conrad.test@my.unt.edu"
    dup = client.post("/auth/register", json={"email": "CONRAD.TEST@my.unt.edu", "password": "hunter22!"})
    assert dup.status_code == 409
    assert client.post("/auth/register", json={"email": "x@my.unt.edu", "password": "short"}).status_code == 422
    assert login(client, "conrad.test@my.unt.edu", "hunter22!")["access_token"]
    assert login(client, t["user"]["username"], "hunter22!")["access_token"]  # username login
    assert client.post("/auth/login", json={"identifier": "conrad.test@my.unt.edu", "password": "nope"}).status_code == 401
    assert client.get("/me").status_code == 401
    new = client.post("/auth/refresh", json={"refresh_token": t["refresh_token"]}).json()
    assert client.get("/me", headers=auth(new["access_token"])).json()["username"] == t["user"]["username"]
    # an access token is not a refresh token
    assert client.post("/auth/refresh", json={"refresh_token": t["access_token"]}).status_code == 401


def test_forgot_password_flow(client):
    t = signup(client, "conrad.test@my.unt.edu", display_name="Conrad W")
    assert client.post("/auth/forgot-password", json={"email": "gdavid.test@my.unt.edu"}).status_code == 202
    assert mailer.outbox == []  # no email for unknown accounts, but the same response
    assert client.post("/auth/forgot-password", json={"email": "conrad.test@my.unt.edu"}).status_code == 202
    code = mailer.outbox[-1]["body"].split("code is ")[1][:6]
    body = {"email": "conrad.test@my.unt.edu", "new_password": "brand-new-pw1"}
    wrong = "000000" if code != "000000" else "111111"
    assert client.post("/auth/reset-password", json={**body, "code": wrong}).status_code == 400
    assert client.post("/auth/reset-password", json={**body, "code": code}).status_code == 200
    assert client.post("/auth/reset-password", json={**body, "code": code}).status_code == 400  # single use
    assert client.get("/me", headers=auth(t["access_token"])).status_code == 401  # old sessions revoked
    assert login(client, "conrad.test@my.unt.edu", "brand-new-pw1")


# ------------------------------------------------------------------ profile / settings / interests
def test_profile_settings_devices_delete(client, user):
    r = client.patch("/me", json={"display_name": "David A", "bio": "hi"}, headers=user)
    assert r.json()["display_name"] == "David A"
    assert client.patch("/me", json={"username": "cody"}, headers=user).status_code == 409
    s = client.patch("/me/settings", json={"theme": "dark", "push_enabled": False}, headers=user).json()
    assert s["theme"] == "dark" and s["push_enabled"] is False and s["reminders_enabled"] is True
    assert client.patch("/me/settings", json={"theme": "neon"}, headers=user).status_code == 422
    assert client.post("/me/devices", json={"token": "fcm-token-123456", "platform": "android"},
                       headers=user).status_code == 204
    assert client.post("/me/change-password", json={"current_password": "x", "new_password": "newpassword1"},
                       headers=user).status_code == 400
    assert client.delete("/me", headers=user).status_code == 204
    assert client.get("/me", headers=user).status_code == 401


def test_interests_and_recommendations(client, user):
    interests = client.get("/interests").json()
    assert {"Art", "Sports", "Chess"} <= {i["name"] for i in interests}
    art = next(i["id"] for i in interests if i["name"] == "Art")
    r = client.put("/me/interests", json={"interest_ids": [art], "custom": ["Pottery"]}, headers=user)
    assert {i["name"] for i in r.json()} == {"Art", "Pottery"}
    assert client.put("/me/interests", json={"interest_ids": [9999]}, headers=user).status_code == 422
    recs = client.get("/events/recommended", headers=user).json()
    assert recs, "should recommend something"
    assert recs[0]["category"]["name"] == "Art & Design"
    assert recs[0]["reasons"] and "Art" in recs[0]["reasons"][0]
    assert "Pottery" not in {i["name"] for i in client.get("/interests").json()}  # custom never leaks
    client.post(f"/events/{recs[0]['id']}/interest", headers=user)  # RSVP'd events drop out
    assert recs[0]["id"] not in {e["id"] for e in client.get("/events/recommended", headers=user).json()}


def test_recommendations_fallback_for_new_user(client, user):
    assert len(client.get("/events/recommended", headers=user).json()) >= 3


# ------------------------------------------------------------------ events
def test_event_validation_and_moderation(client, user, admin):
    cid = cat_id(client, "Art & Design")
    bad = [{"title": ""}, {"description": "short"}, {"location_name": ""}, {"starts_at": iso(days=-1)},
           {"ends_at": iso(days=3)}, {"category_id": 9999}]
    for over in bad:
        r = client.post("/events", json=valid_event(cid, **over), headers=user)
        assert r.status_code == 422, (over, r.text)
    assert client.post("/events", json=valid_event(cid)).status_code == 401

    ev = client.post("/events", json=valid_event(cid), headers=user).json()
    assert ev["status"] == "active" and ev["is_host"] is True  # no admin approval needed
    assert ev["id"] in {e["id"] for e in client.get("/events?limit=100").json()}  # visible right away
    assert client.get(f"/events/{ev['id']}").status_code == 200
    assert [e["id"] for e in client.get("/me/events?role=hosting", headers=user).json()] == [ev["id"]]
    assert client.get("/me", headers=user).json()["role"] == "attendee"  # hosting does not change the account role

    assert client.post(f"/admin/events/{ev['id']}/approve", headers=user).status_code == 403
    assert client.post(f"/admin/events/{ev['id']}/approve", headers=admin).json()["status"] == "active"
    assert ev["id"] in {e["id"] for e in client.get("/events?limit=100").json()}
    r = client.patch(f"/events/{ev['id']}", json={"title": "Sketch Night 2"}, headers=user)
    assert r.json()["title"] == "Sketch Night 2"
    assert client.patch(f"/events/{ev['id']}", json={"ends_at": iso(days=1)}, headers=user).status_code == 422
    assert client.patch(f"/admin/events/{ev['id']}", json={"title": "Edited by admin"},
                        headers=admin).json()["title"] == "Edited by admin"
    assert client.delete(f"/admin/events/{ev['id']}", headers=admin).status_code == 204
    assert client.get(f"/events/{ev['id']}", headers=user).status_code == 404


def test_no_events_wait_for_approval_by_default(client, admin):
    assert client.get("/admin/events?status=pending", headers=admin).json() == []


def test_optional_approval_flag_still_works(client, user, admin, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "require_event_approval", True)
    ev = client.post("/events", json=valid_event(cat_id(client, "Music")), headers=user).json()
    assert ev["status"] == "pending"
    assert client.get(f"/events/{ev['id']}").status_code == 404  # hidden until approved
    assert client.post(f"/admin/events/{ev['id']}/approve", headers=admin).json()["status"] == "active"


def test_admin_created_events_skip_review(client, admin):
    ev = client.post("/events", json=valid_event(cat_id(client, "Music")), headers=admin).json()
    assert ev["status"] == "active"


def test_event_people_lists_organizer_first(client, user):
    ev = client.get("/events?q=watercolor meetup").json()[0]
    client.post(f"/events/{ev['id']}/interest", headers=user)
    people = client.get(f"/events/{ev['id']}/people").json()
    assert people[0]["role"] == "organizer" and people[0]["user"]["id"] == ev["host"]["id"]
    assert all(p["role"] == "attendee" for p in people[1:]) and len(people) >= 2
    assert len({p["user"]["id"] for p in people}) == len(people)  # host never listed twice


def test_followers_and_following_lists(client, user):
    a = client.get("/users/search?q=david", headers=user).json()[0]
    assert client.get(f"/users/{a['id']}/followers").status_code == 401
    client.post(f"/users/{a['id']}/follow", headers=user)
    me = client.get("/me", headers=user).json()
    assert [u["id"] for u in client.get(f"/users/{a['id']}/followers", headers=user).json()][0] == me["id"]
    assert [u["id"] for u in client.get(f"/users/{me['id']}/following", headers=user).json()] == [a["id"]]
    assert client.get("/users/999999/followers", headers=user).status_code == 404


def test_cancel_event_notifies_attendees(client, user):
    host = auth(signup(client, "david.test@my.unt.edu", display_name="David A")["access_token"])
    ev = client.post("/events", json=valid_event(cat_id(client, "Social")), headers=host).json()
    admin = auth(login(client, "admin@socialsponge.app", "admin12345")["access_token"])
    client.post(f"/admin/events/{ev['id']}/approve", headers=admin)
    client.post(f"/events/{ev['id']}/interest", headers=user)
    assert client.post(f"/events/{ev['id']}/cancel", headers=user).status_code == 403
    assert client.post(f"/events/{ev['id']}/cancel", headers=host).json()["status"] == "cancelled"
    notes = client.get("/notifications", headers=user).json()
    assert any(n["kind"] == "cancelled" for n in notes["items"]) and notes["unread_count"] >= 1
    assert client.patch(f"/events/{ev['id']}", json={"title": "Nope nope"}, headers=host).status_code == 409
    assert client.post(f"/events/{ev['id']}/interest", headers=user).status_code == 409
    client.post("/notifications/read-all", headers=user)
    assert client.get("/notifications", headers=user).json()["unread_count"] == 0


def test_rsvp_save_attendees(client, user):
    ev = client.get("/events?q=watercolor meetup").json()[0]
    r = client.post(f"/events/{ev['id']}/interest", headers=user).json()
    assert r["interested"] and r["interested_count"] == ev["interested_count"] + 1
    assert client.post(f"/events/{ev['id']}/interest", headers=user).json()["interested_count"] == r["interested_count"]
    detail = client.get(f"/events/{ev['id']}", headers=user).json()
    assert detail["is_interested"] is True and detail["interested_count"] == r["interested_count"]
    people = client.get(f"/events/{ev['id']}/attendees").json()
    assert len(people) == r["interested_count"] and people[0]["user"]["id"]
    assert client.get("/me/events?role=going", headers=user).json()[0]["id"] == ev["id"]
    host = login(client, ev["host"]["username"], "unt123")
    assert any(n["kind"] == "interest"
               for n in client.get("/notifications", headers=auth(host["access_token"])).json()["items"])
    assert client.delete(f"/events/{ev['id']}/interest", headers=user).json()["interested"] is False
    assert client.post(f"/events/{ev['id']}/save", headers=user).status_code == 204
    assert client.post(f"/events/{ev['id']}/save", headers=user).status_code == 204  # idempotent
    assert [e["id"] for e in client.get("/me/saved", headers=user).json()] == [ev["id"]]
    assert client.get(f"/events/{ev['id']}", headers=user).json()["is_saved"] is True
    client.delete(f"/events/{ev['id']}/save", headers=user)
    assert client.get("/me/saved", headers=user).json() == []


def test_search_filters_and_near(client):
    assert {e["title"] for e in client.get("/events?q=watercolor").json()} == {
        "Watercolor Meetup", "Watercolor Basics Workshop"}
    assert client.get("/events?q=100%25").json() == []  # % is escaped, not a wildcard
    sports = cat_id(client, "Sports")
    assert {e["category"]["name"] for e in client.get(f"/events?category_id={sports}").json()} == {"Sports"}
    start, end = iso(days=5), iso(days=7)
    in_range = client.get("/events", params={"date_from": start, "date_to": end}).json()
    assert in_range and all(start <= e["starts_at"] < end for e in in_range)
    near = client.get(f"/events?lat={LAT}&lng={LNG}&radius_km=1&sort=distance").json()
    assert near and all(e["distance_km"] <= 1 for e in near)
    assert [e["distance_km"] for e in near] == sorted(e["distance_km"] for e in near)
    assert client.get(f"/events?lat={LAT + 1}&lng={LNG}&radius_km=1").json() == []
    page1 = client.get("/events?limit=3").json()
    page2 = client.get("/events?limit=3&offset=3").json()
    assert len(page1) == 3 and not {e["id"] for e in page1} & {e["id"] for e in page2}


def test_calendar_summary(client):
    now = datetime.now(UTC)
    nxt = (now.replace(day=1) + timedelta(days=32)).replace(day=1)
    a = client.get(f"/events/calendar/summary?year={now.year}&month={now.month}").json()
    b = client.get(f"/events/calendar/summary?year={nxt.year}&month={nxt.month}").json()
    total = sum(a["days"].values()) + sum(b["days"].values())
    assert 0 < total <= len(client.get("/events?limit=100&include_past=true").json())


# ------------------------------------------------------------------ orders
def test_orders(client, user):
    free = client.get("/events?q=Pickup Soccer").json()[0]
    o = client.post(f"/events/{free['id']}/orders", json={"quantity": 1}, headers=user).json()
    assert o["total_cents"] == 0 and o["fee_cents"] == 0 and o["order_number"].startswith("SC-")
    paid = client.get("/events?q=Late Night Trivia").json()[0]
    o = client.post(f"/events/{paid['id']}/orders", json={"quantity": 2}, headers=user).json()
    assert o["unit_price_cents"] == 500 and o["fee_cents"] == 99 and o["total_cents"] == 1099
    assert o["ticket_code"].endswith(o["order_number"]) and o["event"]["is_interested"]
    assert client.get(f"/orders/{o['id']}", headers=user).json()["order_number"] == o["order_number"]
    assert len(client.get("/me/orders", headers=user).json()) == 2
    other = auth(signup(client, "conrad.other@my.unt.edu", display_name="Conrad W")["access_token"])
    assert client.get(f"/orders/{o['id']}", headers=other).status_code == 404
    assert client.post(f"/events/{paid['id']}/orders", json={"quantity": 0}, headers=user).status_code == 422


# ------------------------------------------------------------------ admin
def test_admin_users(client, user, admin):
    assert client.get("/admin/users", headers=user).status_code == 403
    users = client.get("/admin/users?q=kevin.test", headers=admin).json()
    assert len(users) == 1
    uid = users[0]["id"]
    assert client.post(f"/admin/users/{uid}/disable", headers=admin).json()["is_active"] is False
    assert client.get("/me", headers=user).status_code == 401  # existing session killed
    assert client.post("/auth/login", json={"identifier": "kevin.test@my.unt.edu",
                                            "password": "hunter22!"}).status_code == 403
    assert client.post(f"/admin/users/{uid}/enable", headers=admin).json()["is_active"] is True
    me_admin = client.get("/admin/users?q=admin@", headers=admin).json()[0]
    assert client.post(f"/admin/users/{me_admin['id']}/disable", headers=admin).status_code == 409
    assert client.delete(f"/admin/users/{uid}", headers=admin).status_code == 204
    assert client.get("/admin/users?q=kevin.test", headers=admin).json() == []


def test_admin_categories(client, user, admin):
    assert client.post("/admin/categories", json={"name": "Pets", "emoji": "🐶"}, headers=user).status_code == 403
    c = client.post("/admin/categories", json={"name": "Pets", "emoji": "🐶"}, headers=admin).json()
    assert client.post("/admin/categories", json={"name": "pets"}, headers=admin).status_code == 409
    assert client.patch(f"/admin/categories/{c['id']}", json={"name": "Pet Meetups"},
                        headers=admin).json()["name"] == "Pet Meetups"
    music = cat_id(client, "Music")
    assert client.delete(f"/admin/categories/{music}", headers=admin).status_code == 409  # has events
    assert client.delete(f"/admin/categories/{music}?reassign_to={c['id']}", headers=admin).status_code == 204
    assert client.delete(f"/admin/categories/{c['id']}", headers=admin).status_code == 409  # now used
    names = {x["name"] for x in client.get("/categories").json()}
    assert "Music" not in names and "Pet Meetups" in names


# ------------------------------------------------------------------ social
def test_messages_and_clubs(client, user):
    ev = client.get("/events?q=watercolor meetup").json()[0]
    host_id = ev["host"]["id"]
    assert client.post("/messages", json={"recipient_id": host_id, "body": "Can I bring extra brushes?"},
                       headers=user).status_code == 201
    assert client.post("/messages", json={"body": "x"}, headers=user).status_code == 422
    host = auth(login(client, ev["host"]["username"], "unt123")["access_token"])
    convo = client.get("/messages/conversations", headers=host).json()
    assert convo[0]["kind"] == "direct" and convo[0]["unread"] is True
    me_id = client.get("/me", headers=user).json()["id"]
    thread = client.get(f"/messages/direct/{me_id}", headers=host).json()
    assert thread[0]["body"].startswith("Can I") and thread[0]["mine"] is False
    assert client.get("/messages/conversations", headers=host).json()[0]["unread"] is False
    chess = next(c for c in client.get("/clubs", headers=user).json() if c["name"] == "Chess Club")
    assert chess["is_member"] is False
    assert client.post("/messages", json={"club_id": chess["id"], "body": "hi all"}, headers=user).status_code == 403
    joined = client.post(f"/clubs/{chess['id']}/join", headers=user).json()
    assert joined["is_member"] and joined["member_count"] == chess["member_count"] + 1
    assert client.post("/messages", json={"club_id": chess["id"], "body": "hi all"}, headers=user).status_code == 201
    assert client.get(f"/messages/club/{chess['id']}", headers=user).json()[-1]["body"] == "hi all"
    assert any(c["kind"] == "club" for c in client.get("/messages/conversations", headers=user).json())
    assert client.delete(f"/clubs/{chess['id']}/join", headers=user).json()["is_member"] is False


def test_user_search(client, user):
    r = client.get("/users/search?q=cody", headers=user).json()
    assert [u["display_name"] for u in r] == ["Cody S"]
    assert client.get("/users/search?q=kevin.test", headers=user).json() == []  # never returns yourself
    assert client.get("/users/search?q=c", headers=user).status_code == 422
    assert client.get("/users/search?q=cody").status_code == 401


def test_follow_and_public_profile(client, user):
    ev = client.get("/events?q=watercolor meetup").json()[0]
    hid = ev["host"]["id"]
    before = client.get(f"/users/{hid}", headers=user).json()
    assert before["is_following"] is False and before["email"] is None
    assert client.post(f"/users/{hid}/follow", headers=user).status_code == 204
    after = client.get(f"/users/{hid}", headers=user).json()
    assert after["is_following"] and after["followers_count"] == before["followers_count"] + 1
    assert before["headline"].startswith("Member")
