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


async def test_ai_health_reports_outcome(client):
    from backend.api import health

    health._ai_check.update(at=None, result=None)
    body = (await client.get("/api/health/ai")).json()
    assert body["configured"] is True and body["generate"] == "ok" and body["embed"] == "ok"
    assert "key" not in str(body).lower()


async def test_interactive_calls_fail_fast_on_quota(monkeypatch):
    import httpx

    from backend.services import gemini

    calls = {"n": 0}

    async def handler(request):
        calls["n"] += 1
        return httpx.Response(429, headers={"retry-after": "60"}, json={"error": {"message": "quota"}})

    client = gemini.GeminiClient("test-key")
    client._http = httpx.AsyncClient(base_url="https://example.test", transport=httpx.MockTransport(handler))
    gemini.interactive.set(True)
    try:
        await client.generate("hi")
    except gemini.AIError as exc:
        assert exc.retryable and "429" in str(exc)
    # One try per model (primary + fallbacks), no minute-long wait inside a user request.
    assert calls["n"] == len(client._model_order())
    gemini.interactive.set(False)


async def test_fallback_model_used_when_primary_overloaded():
    import httpx

    from backend.services import gemini

    seen = []

    async def handler(request):
        model = request.url.path.split("/models/")[1].split(":")[0]
        seen.append(model)
        if len(seen) == 1:
            return httpx.Response(503, json={"error": {"message": "high demand"}})
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "OK"}]}}]})

    client = gemini.GeminiClient("test-key")
    client._http = httpx.AsyncClient(base_url="https://example.test", transport=httpx.MockTransport(handler))
    gemini.interactive.set(True)
    assert await client.generate("hi") == "OK"
    assert seen[0] != seen[1] and client.chat_model == seen[1]
    # The working fallback is tried first next time.
    assert await client.generate("again") == "OK" and seen[2] == seen[1]
    gemini.interactive.set(False)
