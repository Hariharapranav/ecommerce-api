import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
class TestCart:
    async def _create_product(self, client, admin_headers, name="Cart Item", price=100.0):
        resp = await client.post(
            "/api/v1/products/",
            json={"name": name, "slug": name.lower().replace(" ", "-"), "price": price},
            headers=admin_headers,
        )
        return resp.json()

    async def _set_inventory(self, client, admin_headers, product_id, qty=50):
        await client.put(
            f"/api/v1/inventory/{product_id}",
            json={"quantity": qty},
            headers=admin_headers,
        )

    async def test_get_empty_cart(self, client: AsyncClient, user_headers):
        response = await client.get("/api/v1/cart/", headers=user_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["items"] == []
        assert data["total_amount"] == 0.0

    async def test_add_item_to_cart(self, client: AsyncClient, user_headers, admin_headers):
        product = await self._create_product(client, admin_headers)
        await self._set_inventory(client, admin_headers, product["id"])

        response = await client.post(
            "/api/v1/cart/items",
            json={"product_id": product["id"], "quantity": 2},
            headers=user_headers,
        )
        assert response.status_code == 201
        data = response.json()
        assert len(data["items"]) == 1
        assert data["items"][0]["quantity"] == 2
        assert data["total_amount"] == 200.0

    async def test_add_item_increments_existing(self, client: AsyncClient, user_headers, admin_headers):
        product = await self._create_product(client, admin_headers, "Duplicate Item", 50.0)
        await self._set_inventory(client, admin_headers, product["id"], 100)

        await client.post(
            "/api/v1/cart/items",
            json={"product_id": product["id"], "quantity": 1},
            headers=user_headers,
        )
        resp = await client.post(
            "/api/v1/cart/items",
            json={"product_id": product["id"], "quantity": 2},
            headers=user_headers,
        )
        assert resp.status_code == 201
        # Find item and check qty is 3
        items = resp.json()["items"]
        item = next(i for i in items if i["product_id"] == product["id"])
        assert item["quantity"] == 3

    async def test_update_cart_item(self, client: AsyncClient, user_headers, admin_headers):
        product = await self._create_product(client, admin_headers, "Update Item", 75.0)
        await self._set_inventory(client, admin_headers, product["id"])

        add_resp = await client.post(
            "/api/v1/cart/items",
            json={"product_id": product["id"], "quantity": 1},
            headers=user_headers,
        )
        item_id = add_resp.json()["items"][-1]["id"]

        update_resp = await client.put(
            f"/api/v1/cart/items/{item_id}",
            json={"quantity": 5},
            headers=user_headers,
        )
        assert update_resp.status_code == 200
        items = update_resp.json()["items"]
        item = next(i for i in items if i["id"] == item_id)
        assert item["quantity"] == 5

    async def test_remove_cart_item(self, client: AsyncClient, user_headers, admin_headers):
        product = await self._create_product(client, admin_headers, "Remove Item", 20.0)
        await self._set_inventory(client, admin_headers, product["id"])

        add_resp = await client.post(
            "/api/v1/cart/items",
            json={"product_id": product["id"], "quantity": 1},
            headers=user_headers,
        )
        item_id = add_resp.json()["items"][-1]["id"]

        del_resp = await client.delete(
            f"/api/v1/cart/items/{item_id}", headers=user_headers
        )
        assert del_resp.status_code == 204

    async def test_clear_cart(self, client: AsyncClient, user_headers, admin_headers):
        product = await self._create_product(client, admin_headers, "Clear Item", 10.0)
        await self._set_inventory(client, admin_headers, product["id"])

        await client.post(
            "/api/v1/cart/items",
            json={"product_id": product["id"], "quantity": 1},
            headers=user_headers,
        )
        clear_resp = await client.delete("/api/v1/cart/", headers=user_headers)
        assert clear_resp.status_code == 204

        get_resp = await client.get("/api/v1/cart/", headers=user_headers)
        assert get_resp.json()["items"] == []

    async def test_insufficient_stock_rejected(self, client: AsyncClient, user_headers, admin_headers):
        product = await self._create_product(client, admin_headers, "Low Stock", 50.0)
        await self._set_inventory(client, admin_headers, product["id"], qty=2)

        resp = await client.post(
            "/api/v1/cart/items",
            json={"product_id": product["id"], "quantity": 10},
            headers=user_headers,
        )
        assert resp.status_code == 400
        assert "Insufficient stock" in resp.json()["detail"]
