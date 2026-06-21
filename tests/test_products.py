import pytest
from httpx import AsyncClient

from app.models.inventory import Inventory
from app.models.product import Product
from sqlalchemy.ext.asyncio import AsyncSession


@pytest.mark.asyncio
class TestProducts:
    async def test_create_product_as_admin(self, client: AsyncClient, admin_headers, test_admin):
        response = await client.post(
            "/api/v1/products/",
            json={
                "name": "Test Widget",
                "slug": "test-widget",
                "description": "A great widget",
                "price": 299.99,
                "sku": "WDG-001",
                "images": ["https://example.com/widget.jpg"],
            },
            headers=admin_headers,
        )
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "Test Widget"
        assert data["price"] == 299.99
        assert data["sku"] == "WDG-001"
        assert data["is_active"] is True
        return data

    async def test_create_product_as_customer_forbidden(self, client: AsyncClient, user_headers):
        response = await client.post(
            "/api/v1/products/",
            json={"name": "Unauthorized", "slug": "unauth", "price": 10.0},
            headers=user_headers,
        )
        assert response.status_code == 403

    async def test_list_products(self, client: AsyncClient, user_headers, admin_headers, test_admin):
        # Create a product first
        await client.post(
            "/api/v1/products/",
            json={"name": "Listed Product", "slug": "listed-product", "price": 150.0},
            headers=admin_headers,
        )
        response = await client.get("/api/v1/products/", headers=user_headers)
        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert "total" in data
        assert "pages" in data

    async def test_list_products_search(self, client: AsyncClient, user_headers, admin_headers):
        await client.post(
            "/api/v1/products/",
            json={"name": "Unique SearchProduct XYZ", "slug": "unique-xyz", "price": 50.0},
            headers=admin_headers,
        )
        response = await client.get(
            "/api/v1/products/?search=Unique+SearchProduct", headers=user_headers
        )
        assert response.status_code == 200
        items = response.json()["items"]
        assert any("SearchProduct" in p["name"] for p in items)

    async def test_get_product_detail(self, client: AsyncClient, user_headers, admin_headers):
        create_resp = await client.post(
            "/api/v1/products/",
            json={"name": "Detail Product", "slug": "detail-product", "price": 99.0},
            headers=admin_headers,
        )
        product_id = create_resp.json()["id"]

        response = await client.get(f"/api/v1/products/{product_id}", headers=user_headers)
        assert response.status_code == 200
        assert response.json()["id"] == product_id

    async def test_update_product(self, client: AsyncClient, admin_headers):
        create_resp = await client.post(
            "/api/v1/products/",
            json={"name": "Old Name", "slug": "old-name", "price": 100.0},
            headers=admin_headers,
        )
        product_id = create_resp.json()["id"]

        response = await client.put(
            f"/api/v1/products/{product_id}",
            json={"name": "New Name", "price": 120.0},
            headers=admin_headers,
        )
        assert response.status_code == 200
        assert response.json()["name"] == "New Name"
        assert response.json()["price"] == 120.0

    async def test_soft_delete_product(self, client: AsyncClient, admin_headers):
        create_resp = await client.post(
            "/api/v1/products/",
            json={"name": "To Delete", "slug": "to-delete", "price": 10.0},
            headers=admin_headers,
        )
        product_id = create_resp.json()["id"]

        response = await client.delete(f"/api/v1/products/{product_id}", headers=admin_headers)
        assert response.status_code == 204

        # Verify it's now inactive
        detail = await client.get(f"/api/v1/products/{product_id}", headers=admin_headers)
        assert detail.status_code == 404  # is_active=False filtered out

    async def test_get_nonexistent_product(self, client: AsyncClient, user_headers):
        import uuid
        response = await client.get(
            f"/api/v1/products/{uuid.uuid4()}", headers=user_headers
        )
        assert response.status_code == 404
