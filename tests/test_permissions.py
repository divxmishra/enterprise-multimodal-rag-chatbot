"""Phase 2: RBAC, organization isolation, department scope, user management."""
from conftest import PASSWORD, bearer, make_super_admin, register, sql


async def _org_admin(client, email, org):
    data = await register(client, email, org=org)
    return data["access_token"], data["user"]


async def _create_user(client, token, email, roles=None, department_id=None, expect=201):
    body = {"name": "Member", "email": email, "password": PASSWORD, "designation": "Analyst"}
    if roles:
        body["roles"] = roles
    if department_id:
        body["department_id"] = department_id
    r = await client.post("/api/admin/users", headers=bearer(token), json=body)
    assert r.status_code == expect, r.text
    return r.json()


async def _login(client, email, password=PASSWORD):
    r = await client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


async def test_org_admin_creates_department_and_user(client):
    token, _ = await _org_admin(client, "admin@acme.com", "Acme")
    dept = await client.post("/api/departments", headers=bearer(token), json={"name": "HR"})
    assert dept.status_code == 201
    user = await _create_user(client, token, "emp@acme.com", department_id=dept.json()["id"])
    assert user["roles"] == ["employee"] and user["department"]["name"] == "HR"
    assert await _login(client, "emp@acme.com")


async def test_employee_cannot_use_admin_endpoints(client):
    token, _ = await _org_admin(client, "admin2@acme.com", "Acme")
    await _create_user(client, token, "emp2@acme.com")
    emp = await _login(client, "emp2@acme.com")
    assert (await client.get("/api/admin/users", headers=bearer(emp))).status_code == 403
    assert (await client.post("/api/departments", headers=bearer(emp), json={"name": "X"})).status_code == 403
    assert (await client.get("/api/admin/audit-logs", headers=bearer(emp))).status_code == 403
    assert (await client.get("/api/admin/organizations", headers=bearer(emp))).status_code == 403
    r = await client.post("/api/admin/users", headers=bearer(emp),
                          json={"name": "Z", "email": "z@acme.com", "password": PASSWORD, "designation": "Z"})
    assert r.status_code == 403
    # Employees can still read their org's departments.
    assert (await client.get("/api/departments", headers=bearer(emp))).status_code == 200


async def test_cross_organization_isolation(client):
    acme, _ = await _org_admin(client, "boss@acme.com", "Acme")
    globex, _ = await _org_admin(client, "boss@globex.com", "Globex")
    acme_emp = await _create_user(client, acme, "worker@acme.com")
    acme_dept = (await client.post("/api/departments", headers=bearer(acme), json={"name": "Finance"})).json()

    listed = (await client.get("/api/admin/users", headers=bearer(globex))).json()
    assert [u["email"] for u in listed] == ["boss@globex.com"]

    # Other tenant's ids look like they don't exist.
    assert (await client.get(f"/api/admin/users/{acme_emp['id']}", headers=bearer(globex))).status_code == 404
    assert (await client.patch(f"/api/admin/users/{acme_emp['id']}", headers=bearer(globex),
                               json={"is_active": False})).status_code == 404
    assert (await client.patch(f"/api/departments/{acme_dept['id']}", headers=bearer(globex),
                               json={"name": "Stolen"})).status_code == 404
    assert (await client.delete(f"/api/departments/{acme_dept['id']}", headers=bearer(globex))).status_code == 404
    depts = (await client.get("/api/departments", headers=bearer(globex))).json()
    assert depts == []
    # Can't list another org by passing its id either.
    acme_org = (await client.get("/api/organizations/me", headers=bearer(acme))).json()["id"]
    assert (await client.get(f"/api/departments?organization_id={acme_org}", headers=bearer(globex))).status_code == 404
    # Can't put a user into another org's department.
    await _create_user(client, globex, "x@globex.com", department_id=acme_dept["id"], expect=400)
    # Can't create users in another org.
    r = await client.post("/api/admin/users", headers=bearer(globex), json={
        "name": "Spy", "email": "spy@globex.com", "password": PASSWORD, "designation": "Spy", "organization_id": acme_org})
    assert r.status_code == 403


async def test_audit_logs_are_org_scoped(client):
    acme, _ = await _org_admin(client, "a@acme.com", "Acme")
    globex, _ = await _org_admin(client, "a@globex.com", "Globex")
    await _create_user(client, acme, "new@acme.com")
    acme_logs = (await client.get("/api/admin/audit-logs", headers=bearer(acme))).json()
    globex_logs = (await client.get("/api/admin/audit-logs", headers=bearer(globex))).json()
    assert "user.created" in [l["action"] for l in acme_logs]
    assert "user.created" not in [l["action"] for l in globex_logs]
    acme_org = (await client.get("/api/organizations/me", headers=bearer(acme))).json()["id"]
    assert {l["organization_id"] for l in acme_logs} == {acme_org}


async def test_org_admin_cannot_grant_super_admin(client):
    token, _ = await _org_admin(client, "o@acme.com", "Acme")
    await _create_user(client, token, "wannabe@acme.com", roles=["super_admin"], expect=403)
    emp = await _create_user(client, token, "e@acme.com")
    r = await client.patch(f"/api/admin/users/{emp['id']}", headers=bearer(token), json={"roles": ["super_admin"]})
    assert r.status_code == 403


async def test_role_change_takes_effect_immediately_and_is_audited(client):
    token, _ = await _org_admin(client, "o2@acme.com", "Acme")
    emp = await _create_user(client, token, "promote@acme.com")
    emp_token = await _login(client, "promote@acme.com")
    assert (await client.get("/api/admin/users", headers=bearer(emp_token))).status_code == 403

    r = await client.patch(f"/api/admin/users/{emp['id']}", headers=bearer(token), json={"roles": ["org_admin"]})
    assert r.status_code == 200 and r.json()["roles"] == ["org_admin"]
    # Same access token, new permissions: roles are read from the DB per request.
    assert (await client.get("/api/admin/users", headers=bearer(emp_token))).status_code == 200

    rows = await sql("SELECT details FROM audit_logs WHERE action = 'user.roles_changed'")
    assert len(rows) == 1 and '"org_admin"' in rows[0]["details"]


async def test_cannot_remove_last_org_admin(client):
    token, me = await _org_admin(client, "solo@acme.com", "Acme")
    r = await client.patch(f"/api/admin/users/{me['id']}", headers=bearer(token), json={"roles": ["employee"]})
    assert r.status_code == 409
    r = await client.patch(f"/api/admin/users/{me['id']}", headers=bearer(token), json={"is_active": False})
    assert r.status_code == 400  # cannot deactivate yourself


async def test_deactivation_ends_sessions(client):
    token, _ = await _org_admin(client, "o3@acme.com", "Acme")
    emp = await _create_user(client, token, "bye@acme.com")
    emp_token = await _login(client, "bye@acme.com")
    r = await client.patch(f"/api/admin/users/{emp['id']}", headers=bearer(token), json={"is_active": False})
    assert r.status_code == 200 and r.json()["is_active"] is False
    assert (await client.get("/api/users/me", headers=bearer(emp_token))).status_code == 401
    login = await client.post("/api/auth/login", json={"email": "bye@acme.com", "password": PASSWORD})
    assert login.status_code == 403


async def test_department_admin_sees_only_own_department(client):
    token, _ = await _org_admin(client, "o4@acme.com", "Acme")
    hr = (await client.post("/api/departments", headers=bearer(token), json={"name": "HR"})).json()
    eng = (await client.post("/api/departments", headers=bearer(token), json={"name": "Engineering"})).json()
    await _create_user(client, token, "hrlead@acme.com", roles=["dept_admin"], department_id=hr["id"])
    await _create_user(client, token, "hr1@acme.com", department_id=hr["id"])
    eng_user = await _create_user(client, token, "eng1@acme.com", department_id=eng["id"])

    lead = await _login(client, "hrlead@acme.com")
    emails = sorted(u["email"] for u in (await client.get("/api/admin/users", headers=bearer(lead))).json())
    assert emails == ["hr1@acme.com", "hrlead@acme.com"]
    assert (await client.get(f"/api/admin/users/{eng_user['id']}", headers=bearer(lead))).status_code == 404
    # Dept admins can view but not manage users.
    assert (await client.patch(f"/api/admin/users/{eng_user['id']}", headers=bearer(lead),
                               json={"name": "X"})).status_code == 403


async def test_dept_admin_requires_department(client):
    token, _ = await _org_admin(client, "o5@acme.com", "Acme")
    await _create_user(client, token, "nodept@acme.com", roles=["dept_admin"], expect=400)


async def test_duplicate_department_name(client):
    token, _ = await _org_admin(client, "o6@acme.com", "Acme")
    assert (await client.post("/api/departments", headers=bearer(token), json={"name": "Ops"})).status_code == 201
    assert (await client.post("/api/departments", headers=bearer(token), json={"name": "Ops"})).status_code == 409


async def test_delete_department_unassigns_users(client):
    token, _ = await _org_admin(client, "o7@acme.com", "Acme")
    dept = (await client.post("/api/departments", headers=bearer(token), json={"name": "Temp"})).json()
    emp = await _create_user(client, token, "t@acme.com", department_id=dept["id"])
    assert (await client.delete(f"/api/departments/{dept['id']}", headers=bearer(token))).status_code == 204
    after = (await client.get(f"/api/admin/users/{emp['id']}", headers=bearer(token))).json()
    assert after["department"] is None


async def test_super_admin_manages_organizations(client):
    acme, _ = await _org_admin(client, "o8@acme.com", "Acme")
    sa = await make_super_admin(client, "root@platform.com")
    orgs = (await client.get("/api/admin/organizations", headers=bearer(sa))).json()
    acme_org = next(o for o in orgs if o["name"] == "Acme")

    # Super admin sees users across orgs and can filter.
    users = (await client.get(f"/api/admin/users?organization_id={acme_org['id']}", headers=bearer(sa))).json()
    assert [u["email"] for u in users] == ["o8@acme.com"]

    r = await client.patch(f"/api/admin/organizations/{acme_org['id']}", headers=bearer(sa), json={"is_active": False})
    assert r.status_code == 200 and r.json()["is_active"] is False
    assert (await client.get("/api/users/me", headers=bearer(acme))).status_code == 401
    login = await client.post("/api/auth/login", json={"email": "o8@acme.com", "password": PASSWORD})
    assert login.status_code == 403


async def test_org_admin_can_rename_own_org_only(client):
    token, _ = await _org_admin(client, "o9@acme.com", "Acme")
    r = await client.patch("/api/organizations/me", headers=bearer(token), json={"name": "Acme Renamed"})
    assert r.status_code == 200 and r.json()["name"] == "Acme Renamed"
    r = await client.patch("/api/organizations/me", headers=bearer(token), json={"is_active": False})
    assert r.status_code == 403


async def test_roles_catalogue(client):
    token, _ = await _org_admin(client, "o10@acme.com", "Acme")
    roles = {r["name"]: r for r in (await client.get("/api/admin/roles", headers=bearer(token))).json()}
    assert set(roles) == {"super_admin", "org_admin", "dept_admin", "employee"}
    assert "users:manage" not in roles["employee"]["permissions"]
    assert "organizations:manage_all" in roles["super_admin"]["permissions"]
