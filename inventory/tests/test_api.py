import pytest
from rest_framework.test import APIClient

from inventory.models import Category, Product, StockMovement

pytestmark = pytest.mark.django_db


def mk(sku, qty=10, thr=5, **kw):
    return Product.objects.create(sku=sku, name=kw.pop("name", sku), price=kw.pop("price", 1), quantity=qty, low_stock_threshold=thr, **kw)


class TestAuth:
    def test_all_endpoints_need_auth(self, anon, product):
        for url in ["/api/categories/", "/api/products/", "/api/products/low-stock/", "/api/movements/", f"/api/products/{product.pk}/"]:
            assert anon.get(url).status_code == 401, url

    def test_register_and_obtain_jwt_then_use_it(self, anon):
        payload = {"username": "newbie", "email": "n@example.com", "password": "Str0ngPass!word"}
        r = anon.post("/api/auth/register/", payload, format="json")
        assert r.status_code == 201 and "password" not in r.json()
        t = anon.post("/api/auth/token/", {"username": "newbie", "password": "Str0ngPass!word"}, format="json")
        assert t.status_code == 200
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION="Bearer " + t.json()["access"])
        assert c.get("/api/products/").status_code == 200
        ref = anon.post("/api/auth/token/refresh/", {"refresh": t.json()["refresh"]}, format="json")
        assert ref.status_code == 200 and "access" in ref.json()

    def test_wrong_password_rejected(self, anon, user):
        assert anon.post("/api/auth/token/", {"username": "alice", "password": "nope"}, format="json").status_code == 401

    def test_garbage_token_rejected(self, anon):
        anon.credentials(HTTP_AUTHORIZATION="Bearer not-a-token")
        assert anon.get("/api/products/").status_code == 401

    def test_register_validation(self, anon, user):
        weak = anon.post("/api/auth/register/", {"username": "x1", "email": "x@e.com", "password": "123"}, format="json")
        dup = anon.post("/api/auth/register/", {"username": "x2", "email": "ALICE@example.com", "password": "Str0ngPass!word"}, format="json")
        taken = anon.post("/api/auth/register/", {"username": "alice", "email": "z@e.com", "password": "Str0ngPass!word"}, format="json")
        assert weak.status_code == dup.status_code == taken.status_code == 400

    def test_register_cannot_make_staff(self, anon, django_user_model):
        anon.post("/api/auth/register/", {"username": "sneaky", "email": "s@e.com", "password": "Str0ngPass!word", "is_staff": True}, format="json")
        assert not django_user_model.objects.get(username="sneaky").is_staff

    def test_health_is_public(self, anon):
        assert anon.get("/api/health/").json() == {"status": "ok"}


class TestPermissions:
    def test_non_staff_cannot_delete(self, api, product, category):
        assert api.delete(f"/api/products/{product.pk}/").status_code == 403
        assert api.delete(f"/api/categories/{category.pk}/").status_code == 403
        assert Product.objects.filter(pk=product.pk).exists()

    def test_staff_can_delete_unreferenced_product(self, staff_api, category):
        p = mk("DEL-1")
        assert staff_api.delete(f"/api/products/{p.pk}/").status_code == 204

    def test_delete_product_with_movements_conflicts(self, staff_api, product):
        staff_api.post("/api/movements/", {"product": product.pk, "movement_type": "IN", "quantity": 1}, format="json")
        r = staff_api.delete(f"/api/products/{product.pk}/")
        assert r.status_code == 409 and Product.objects.filter(pk=product.pk).exists()

    def test_delete_category_with_products_conflicts(self, staff_api, product, category):
        assert staff_api.delete(f"/api/categories/{category.pk}/").status_code == 409

    def test_movements_are_append_only(self, staff_api, product):
        m = staff_api.post("/api/movements/", {"product": product.pk, "movement_type": "IN", "quantity": 1}, format="json").json()
        url = f"/api/movements/{m['id']}/"
        assert staff_api.get(url).status_code == 200
        assert staff_api.put(url, {}, format="json").status_code == 405
        assert staff_api.patch(url, {}, format="json").status_code == 405
        assert staff_api.delete(url).status_code == 405


class TestCategories:
    def test_crud(self, api):
        r = api.post("/api/categories/", {"name": "  Garden  "}, format="json")
        assert r.status_code == 201 and r.json()["name"] == "Garden"
        cid = r.json()["id"]
        assert api.patch(f"/api/categories/{cid}/", {"description": "Outdoors"}, format="json").json()["description"] == "Outdoors"

    def test_duplicate_name_400(self, api, category):
        assert api.post("/api/categories/", {"name": "Tools"}, format="json").status_code == 400

    def test_blank_name_400(self, api):
        assert api.post("/api/categories/", {"name": ""}, format="json").status_code == 400

    def test_product_count(self, api, product):
        assert api.get("/api/categories/").json()["results"][0]["product_count"] == 1


class TestProducts:
    def payload(self, **kw):
        return {"sku": "abc-1", "name": "Widget", "price": "9.99", **kw}

    def test_create_normalises_sku(self, api):
        r = api.post("/api/products/", self.payload(), format="json")
        assert r.status_code == 201
        assert r.json()["sku"] == "ABC-1" and r.json()["quantity"] == 0

    def test_quantity_cannot_be_set_directly(self, api):
        r = api.post("/api/products/", self.payload(quantity=500), format="json")
        assert r.status_code == 201 and r.json()["quantity"] == 0

    def test_quantity_cannot_be_patched(self, api, product):
        api.patch(f"/api/products/{product.pk}/", {"quantity": 999, "name": "Renamed"}, format="json")
        product.refresh_from_db()
        assert product.quantity == 10 and product.name == "Renamed"

    def test_validation(self, api, product):
        assert api.post("/api/products/", self.payload(price="-1"), format="json").status_code == 400
        assert api.post("/api/products/", self.payload(price="abc"), format="json").status_code == 400
        assert api.post("/api/products/", self.payload(sku="HAM-001"), format="json").status_code == 400  # duplicate
        assert api.post("/api/products/", self.payload(sku="hAm-001"), format="json").status_code == 400  # duplicate after normalising
        assert api.post("/api/products/", self.payload(low_stock_threshold=-2), format="json").status_code == 400
        assert api.post("/api/products/", {"name": "No sku", "price": "1"}, format="json").status_code == 400
        assert api.post("/api/products/", self.payload(category=9999), format="json").status_code == 400

    def test_patch_same_sku_on_self_is_ok(self, api, product):
        assert api.patch(f"/api/products/{product.pk}/", {"sku": "ham-001"}, format="json").status_code == 200

    def test_retrieve_404(self, api):
        assert api.get("/api/products/9999/").status_code == 404

    def test_pagination(self, api):
        for i in range(25):
            mk(f"P{i:02d}")
        r = api.get("/api/products/").json()
        assert r["count"] == 25 and len(r["results"]) == 20 and r["next"]
        assert len(api.get("/api/products/?page=2").json()["results"]) == 5
        assert len(api.get("/api/products/?page_size=10").json()["results"]) == 10
        assert len(api.get("/api/products/?page_size=1000").json()["results"]) == 25  # capped at max_page_size=100
        assert api.get("/api/products/?page=99").status_code == 404

    def test_search_filter_ordering(self, api, category):
        mk("SCR-1", name="Screwdriver", price="5", category=category, qty=1, thr=2)
        mk("NAI-1", name="Nails", price="1", qty=500)
        mk("SAW-1", name="Saw", price="20", is_active=False)

        def skus(qs):
            return [p["sku"] for p in api.get(f"/api/products/{qs}").json()["results"]]

        assert skus("?search=screw") == ["SCR-1"]
        assert skus("?search=nai-1") == ["NAI-1"]
        assert set(skus(f"?category={category.pk}")) == {"SCR-1"}
        assert set(skus("?is_active=false")) == {"SAW-1"}
        assert set(skus("?min_price=5&max_price=20")) == {"SCR-1", "SAW-1"}
        assert skus("?ordering=-price") == ["SAW-1", "SCR-1", "NAI-1"]
        assert skus("?ordering=quantity") == ["SCR-1", "SAW-1", "NAI-1"]  # 1, 10, 500
        assert skus("?low_stock=true") == ["SCR-1"]
        assert set(skus("?low_stock=false")) == {"NAI-1", "SAW-1"}

    def test_invalid_filter_value_400(self, api):
        assert api.get("/api/products/?min_price=abc").status_code == 400


class TestLowStockEndpoint:
    def test_lists_only_low_active_lowest_first(self, api):
        mk("OK", qty=100, thr=5)
        mk("LOW2", qty=2, thr=5)
        mk("ZERO", qty=0, thr=5)
        mk("EDGE", qty=5, thr=5)
        mk("OFF", qty=0, thr=5, is_active=False)
        r = api.get("/api/products/low-stock/").json()
        assert [p["sku"] for p in r["results"]] == ["ZERO", "LOW2", "EDGE"]
        assert r["count"] == 3 and all(p["is_low_stock"] for p in r["results"])

    def test_empty(self, api, product):
        assert api.get("/api/products/low-stock/").json()["count"] == 0

    def test_supports_search(self, api):
        mk("AAA", qty=0, name="Alpha")
        mk("BBB", qty=0, name="Beta")
        assert api.get("/api/products/low-stock/?search=alp").json()["count"] == 1

    def test_stock_out_makes_product_appear(self, api, product):
        assert api.get("/api/products/low-stock/").json()["count"] == 0
        api.post("/api/movements/", {"product": product.pk, "movement_type": "OUT", "quantity": 8}, format="json")
        assert api.get("/api/products/low-stock/").json()["count"] == 1


class TestMovementsApi:
    def post(self, api, product, kind, qty, **kw):
        return api.post("/api/movements/", {"product": product.pk, "movement_type": kind, "quantity": qty, **kw}, format="json")

    def test_in_out_adjust_flow(self, api, product, user):
        r = self.post(api, product, "IN", 5, note="delivery")
        assert r.status_code == 201
        body = r.json()
        assert (body["quantity_before"], body["quantity_after"], body["created_by"]) == (10, 15, user.pk)
        assert self.post(api, product, "OUT", 15).status_code == 201
        assert api.get(f"/api/products/{product.pk}/").json()["quantity"] == 0
        assert self.post(api, product, "ADJUST", 7).status_code == 201
        assert api.get(f"/api/products/{product.pk}/").json()["quantity"] == 7

    def test_out_beyond_stock_is_400_and_stock_unchanged(self, api, product):
        r = self.post(api, product, "OUT", 11)
        assert r.status_code == 400 and "Insufficient stock" in str(r.json())
        product.refresh_from_db()
        assert product.quantity == 10 and StockMovement.objects.count() == 0

    def test_validation_errors(self, api, product):
        assert self.post(api, product, "IN", 0).status_code == 400
        assert self.post(api, product, "OUT", -5).status_code == 400
        assert self.post(api, product, "ADJUST", -1).status_code == 400
        assert self.post(api, product, "TELEPORT", 1).status_code == 400
        assert self.post(api, product, "IN", "x").status_code == 400
        assert api.post("/api/movements/", {"product": 9999, "movement_type": "IN", "quantity": 1}, format="json").status_code == 400
        assert api.post("/api/movements/", {"movement_type": "IN", "quantity": 1}, format="json").status_code == 400
        assert StockMovement.objects.count() == 0

    def test_client_cannot_forge_before_after_or_user(self, api, product, staff):
        r = self.post(api, product, "IN", 1, quantity_before=999, quantity_after=999, created_by=staff.pk)
        assert r.status_code == 201
        assert r.json()["quantity_before"] == 10 and r.json()["created_by"] != staff.pk

    def test_inactive_product_400(self, api, product):
        product.is_active = False
        product.save()
        assert self.post(api, product, "IN", 1).status_code == 400

    def test_filters_and_product_history(self, api, product):
        other = mk("OTH", qty=5)
        self.post(api, product, "IN", 1)
        self.post(api, product, "OUT", 2)
        self.post(api, other, "IN", 3)
        assert api.get("/api/movements/").json()["count"] == 3
        assert api.get(f"/api/movements/?product={product.pk}").json()["count"] == 2
        assert api.get("/api/movements/?movement_type=OUT").json()["count"] == 1
        assert api.get("/api/movements/?date_from=2999-01-01").json()["count"] == 0
        assert api.get("/api/movements/?date_to=2999-01-01").json()["count"] == 3
        hist = api.get(f"/api/products/{product.pk}/movements/").json()
        assert hist["count"] == 2 and hist["results"][0]["movement_type"] == "OUT"  # newest first

    def test_unauthenticated_cannot_create(self, anon, product):
        assert self.post(anon, product, "IN", 1).status_code == 401
        assert StockMovement.objects.count() == 0


class TestDocs:
    def test_schema_and_docs_render(self, anon):
        r = anon.get("/api/schema/?format=json")
        assert r.status_code == 200
        paths = r.json()["paths"]
        for p in ["/api/products/", "/api/products/low-stock/", "/api/movements/", "/api/auth/token/"]:
            assert p in paths
        assert anon.get("/api/docs/").status_code == 200
        assert anon.get("/api/redoc/").status_code == 200
