async def test_health_endpoint(client):
    response = await client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


async def test_database_health_reports_pgvector(client):
    response = await client.get("/api/health/database")
    assert response.status_code == 200
    assert response.json() == {"status": "connected", "database": "PostgreSQL", "pgvector": True}


async def test_security_headers(client):
    r = await client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert r.headers["cache-control"] == "no-store"
    docs = await client.get("/docs")
    assert "content-security-policy" not in docs.headers  # Swagger needs its CDN assets


async def test_frontend_pages_served(client):
    assert (await client.get("/")).status_code == 200
    assert (await client.get("/login")).status_code == 200
