import pytest
from httpx import AsyncClient

from app.models.tenant import Tenant


@pytest.mark.asyncio
class TestAuth:
    async def test_register_success(self, client: AsyncClient, test_tenant: Tenant):
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "newuser@test.com",
                "password": "securepass123",
                "full_name": "New User",
                "tenant_slug": test_tenant.slug,
            },
        )
        assert response.status_code == 201
        data = response.json()
        assert data["email"] == "newuser@test.com"
        assert data["role"] == "customer"
        assert "hashed_password" not in data

    async def test_register_duplicate_email(self, client: AsyncClient, test_tenant: Tenant, test_user):
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": test_user.email,
                "password": "anotherpass123",
                "tenant_slug": test_tenant.slug,
            },
        )
        assert response.status_code == 400
        assert "already registered" in response.json()["detail"]

    async def test_register_invalid_tenant(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "test@nonexistent.com",
                "password": "pass12345",
                "tenant_slug": "nonexistent-tenant",
            },
        )
        assert response.status_code == 404

    async def test_login_success(self, client: AsyncClient, test_tenant: Tenant, test_user):
        response = await client.post(
            f"/api/v1/auth/token?tenant_slug={test_tenant.slug}",
            json={"email": test_user.email, "password": "password123"},
        )
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"

    async def test_login_wrong_password(self, client: AsyncClient, test_tenant: Tenant, test_user):
        response = await client.post(
            f"/api/v1/auth/token?tenant_slug={test_tenant.slug}",
            json={"email": test_user.email, "password": "wrongpassword"},
        )
        assert response.status_code == 401

    async def test_get_me(self, client: AsyncClient, test_user, user_headers):
        response = await client.get("/api/v1/auth/me", headers=user_headers)
        assert response.status_code == 200
        assert response.json()["email"] == test_user.email

    async def test_get_me_unauthorized(self, client: AsyncClient):
        response = await client.get("/api/v1/auth/me")
        assert response.status_code == 403

    async def test_refresh_token(self, client: AsyncClient, test_tenant: Tenant, test_user):
        login_resp = await client.post(
            f"/api/v1/auth/token?tenant_slug={test_tenant.slug}",
            json={"email": test_user.email, "password": "password123"},
        )
        refresh_token = login_resp.json()["refresh_token"]

        response = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": refresh_token},
        )
        assert response.status_code == 200
        assert "access_token" in response.json()
