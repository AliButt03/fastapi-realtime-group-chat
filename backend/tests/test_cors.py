import asyncio

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient


def test_configured_frontend_origin_is_allowed(application: FastAPI) -> None:
    async def send_preflight_request():
        transport = ASGITransport(app=application)
        async with AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            return await client.options(
                "/api/v1/groups",
                headers={
                    "Origin": "http://testfrontend",
                    "Access-Control-Request-Method": "GET",
                    "Access-Control-Request-Headers": "Authorization",
                },
            )

    response = asyncio.run(send_preflight_request())

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://testfrontend"
