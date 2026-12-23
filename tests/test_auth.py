"""Phase 2: registration, login, sessions, refresh rotation, logout, demo, rate limits."""
from conftest import PASSWORD, bearer, register, sql

from backend.utils.rate_limit import limiter


async def test_register_creates_org_and_org_admin(client):
    data = await register(client, "Alice@Example.com", org="Acme Corp")
    user = data["user"]
    assert user["email"] == "alice@example.com"  # normalised
    assert user["roles"] == ["org_admin"]
    assert user["organization"]["name"] == "Acme Corp"
    assert "users:manage" in user["permissions"]
    assert data["access_token"] and data["token_type"] == "bearer"
    assert "refresh_token" not in data  # only in the HttpOnly cookie
    assert "password" not in str(data).lower()


async def test_register_sets_httponly_refresh_cookie(client):
    r = await client.post("/api/auth/register", json={
        "name": "Bob", "email": "bob@example.com", "password": PASSWORD, "designation": "QA"})
    cookie = r.headers["set-cookie"].lower()
    assert "refresh_token=" in cookie and "httponly" in cookie and "samesite=strict" in cookie
    assert "path=/api/auth" in cookie


async def test_register_default_org_name(client):
    data = await register(client, "carol@example.com", name="Carol")
    assert data["user"]["organization"]["name"] == "Carol's Organization"


async def test_duplicate_email_rejected_case_insensitive(client):
    await register(client, "dup@example.com")
    r = await client.post("/api/auth/register", json={
        "name": "Dup", "email": "DUP@example.com", "password": PASSWORD, "designation": "QA"})
    assert r.status_code == 409


async def test_register_validation(client):
    short = await client.post("/api/auth/register", json={
        "name": "X1", "email": "x@example.com", "password": "short", "designation": "QA"})
    bad_email = await client.post("/api/auth/register", json={
        "name": "X1", "email": "not-an-email", "password": PASSWORD, "designation": "QA"})
    assert short.status_code == 422 and bad_email.status_code == 422


async def test_password_is_hashed_with_argon2(client):
    await register(client, "hash@example.com")
    rows = await sql("SELECT hashed_password FROM users WHERE email = 'hash@example.com'")
    assert rows[0]["hashed_password"].startswith("$argon2id$")


async def test_login_success_and_failure(client):
    await register(client, "dan@example.com")
    ok = await client.post("/api/auth/login", json={"email": "dan@example.com", "password": PASSWORD})
    assert ok.status_code == 200 and ok.json()["user"]["email"] == "dan@example.com"

    wrong = await client.post("/api/auth/login", json={"email": "dan@example.com", "password": "nope-nope"})
    unknown = await client.post("/api/auth/login", json={"email": "ghost@example.com", "password": "nope-nope"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()  # no user enumeration via message


async def test_me_requires_valid_access_token(client):
    data = await register(client, "erin@example.com")
    assert (await client.get("/api/users/me")).status_code == 401
    assert (await client.get("/api/users/me", headers=bearer("garbage"))).status_code == 401
    me = await client.get("/api/users/me", headers=bearer(data["access_token"]))
    assert me.status_code == 200 and me.json()["email"] == "erin@example.com"


async def test_refresh_token_cannot_be_used_as_access_token(client):
    await register(client, "frank@example.com")
    refresh = client.cookies.get("refresh_token")
    assert (await client.get("/api/users/me", headers=bearer(refresh))).status_code == 401


async def test_refresh_rotates_and_detects_reuse(client, make_client):
    first = await register(client, "gina@example.com")
    old_refresh = client.cookies.get("refresh_token")

    r = await client.post("/api/auth/refresh")
    assert r.status_code == 200
    new_access = r.json()["access_token"]
    assert client.cookies.get("refresh_token") != old_refresh
    assert (await client.get("/api/users/me", headers=bearer(new_access))).status_code == 200

    # An attacker replays the old (already-used) refresh token ...
    attacker = make_client()
    replay = await attacker.post("/api/auth/refresh", headers={"Cookie": f"refresh_token={old_refresh}"})
    assert replay.status_code == 401

    # ... so the whole session is revoked, for the legitimate user too.
    assert (await client.get("/api/users/me", headers=bearer(new_access))).status_code == 401
    assert (await client.get("/api/users/me", headers=bearer(first["access_token"]))).status_code == 401
    assert (await client.post("/api/auth/refresh")).status_code == 401
    rows = await sql("SELECT revoked_reason FROM session_records")
    assert [r["revoked_reason"] for r in rows] == ["refresh_reuse"]


async def test_refresh_without_cookie(client):
    assert (await client.post("/api/auth/refresh")).status_code == 401


async def test_refresh_rejects_foreign_origin(client):
    await register(client, "origin@example.com")
    r = await client.post("/api/auth/refresh", headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


async def test_logout_ends_session(client):
    data = await register(client, "hank@example.com")
    token = data["access_token"]
    r = await client.post("/api/auth/logout", headers=bearer(token))
    assert r.status_code == 204
    assert (await client.get("/api/users/me", headers=bearer(token))).status_code == 401
    assert (await client.post("/api/auth/refresh")).status_code == 401


async def test_logout_all_ends_every_session(client, make_client):
    await register(client, "ivy@example.com")
    other = make_client()
    r2 = await other.post("/api/auth/login", json={"email": "ivy@example.com", "password": PASSWORD})
    token_a = (await client.post("/api/auth/refresh")).json()["access_token"]
    token_b = r2.json()["access_token"]

    assert (await client.post("/api/auth/logout-all", headers=bearer(token_a))).status_code == 204
    assert (await other.get("/api/users/me", headers=bearer(token_b))).status_code == 401
    assert (await other.post("/api/auth/refresh")).status_code == 401


async def test_password_change_revokes_other_sessions(client, make_client):
    data = await register(client, "jack@example.com")
    other = make_client()
    token_b = (await other.post("/api/auth/login", json={"email": "jack@example.com", "password": PASSWORD})).json()["access_token"]

    bad = await client.post("/api/users/me/password", headers=bearer(data["access_token"]),
                            json={"current_password": "wrong-one", "new_password": "Another-Pass-77"})
    assert bad.status_code == 400

    r = await client.post("/api/users/me/password", headers=bearer(data["access_token"]),
                          json={"current_password": PASSWORD, "new_password": "Another-Pass-77"})
    assert r.status_code == 204
    assert (await client.get("/api/users/me", headers=bearer(data["access_token"]))).status_code == 200
    assert (await other.get("/api/users/me", headers=bearer(token_b))).status_code == 401
    old = await client.post("/api/auth/login", json={"email": "jack@example.com", "password": PASSWORD})
    new = await client.post("/api/auth/login", json={"email": "jack@example.com", "password": "Another-Pass-77"})
    assert old.status_code == 401 and new.status_code == 200


async def test_update_profile(client):
    data = await register(client, "kim@example.com")
    r = await client.patch("/api/users/me", headers=bearer(data["access_token"]),
                           json={"name": "Kim Updated", "designation": "Lead"})
    assert r.status_code == 200 and r.json()["name"] == "Kim Updated"


async def test_demo_login_is_read_only(client):
    r = await client.post("/api/auth/demo")
    assert r.status_code == 200
    body = r.json()
    user = body["user"]
    assert user["is_demo"] is True and user["organization"]["is_demo"] is True
    assert user["roles"] == ["employee"]
    assert "documents:upload" not in user["permissions"]
    assert "chat:use" in user["permissions"]
    token = body["access_token"]
    assert (await client.get("/api/users/me", headers=bearer(token))).status_code == 200
    assert (await client.patch("/api/users/me", headers=bearer(token), json={"name": "Hacker"})).status_code == 403
    assert (await client.post("/api/users/me/password", headers=bearer(token),
                              json={"current_password": "x", "new_password": "Whatever-123"})).status_code == 403
    assert (await client.get("/api/admin/users", headers=bearer(token))).status_code == 403


async def test_demo_account_cannot_login_with_password(client):
    rows = await sql("SELECT email FROM users WHERE is_demo")
    r = await client.post("/api/auth/login", json={"email": rows[0]["email"], "password": "!"})
    assert r.status_code == 401


async def test_demo_disabled(client, monkeypatch):
    from backend.config import settings
    monkeypatch.setattr(settings, "DEMO_ENABLED", False)
    assert (await client.post("/api/auth/demo")).status_code == 404


async def test_inactive_user_cannot_login(client):
    await register(client, "leo@example.com")
    await sql("UPDATE users SET is_active = false WHERE email = 'leo@example.com'")
    r = await client.post("/api/auth/login", json={"email": "leo@example.com", "password": PASSWORD})
    assert r.status_code == 403


async def test_login_rate_limited(client):
    await register(client, "mia@example.com")
    limiter.enabled = True
    codes = [
        (await client.post("/api/auth/login", json={"email": "mia@example.com", "password": "wrong-pass"})).status_code
        for _ in range(6)
    ]
    assert codes[:5] == [401] * 5
    assert codes[5] == 429


async def test_failed_and_successful_logins_are_audited(client):
    await register(client, "ned@example.com")
    await client.post("/api/auth/login", json={"email": "ned@example.com", "password": "wrong-pass"})
    await client.post("/api/auth/login", json={"email": "ned@example.com", "password": PASSWORD})
    rows = await sql("SELECT action, details FROM audit_logs ORDER BY created_at")
    actions = [r["action"] for r in rows]
    assert {"organization.created", "user.registered", "login.failed", "login.success"} <= set(actions)
    assert all(PASSWORD not in str(r["details"]) for r in rows)
