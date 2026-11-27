import pytest
from django.db import IntegrityError, transaction

from inventory.models import Product, StockMovement
from inventory.services import StockError, apply_movement

pytestmark = pytest.mark.django_db


def move(product, kind, qty, **kw):
    return apply_movement(product_id=product.pk, movement_type=kind, quantity=qty, **kw)


class TestModels:
    def test_str(self, product, category):
        assert str(product) == "HAM-001 - Hammer" and str(category) == "Tools"

    def test_sku_unique(self, product):
        with pytest.raises(IntegrityError), transaction.atomic():
            Product.objects.create(sku="HAM-001", name="Other", price=1)

    def test_db_rejects_negative_quantity(self, product):
        with pytest.raises(IntegrityError), transaction.atomic():
            Product.objects.filter(pk=product.pk).update(quantity=-1)

    def test_db_rejects_negative_price(self, product):
        with pytest.raises(IntegrityError), transaction.atomic():
            Product.objects.filter(pk=product.pk).update(price=-1)

    def test_is_low_stock_boundary(self, product):
        product.quantity = 3
        assert product.is_low_stock  # equal to threshold counts as low
        product.quantity = 4
        assert not product.is_low_stock
        product.quantity, product.is_active = 0, False
        assert not product.is_low_stock  # inactive products are never flagged

    def test_low_stock_queryset(self, product):
        Product.objects.create(sku="B", name="Fine", price=1, quantity=50, low_stock_threshold=5)
        Product.objects.create(sku="C", name="Low", price=1, quantity=2, low_stock_threshold=5)
        Product.objects.create(sku="D", name="Inactive", price=1, quantity=0, is_active=False)
        assert set(Product.objects.low_stock().values_list("sku", flat=True)) == {"C"}


class TestApplyMovement:
    def test_in_increases_stock_and_records_before_after(self, product, user):
        m = move(product, "IN", 5, user=user, note="restock")
        product.refresh_from_db()
        assert product.quantity == 15
        assert (m.quantity_before, m.quantity_after, m.created_by) == (10, 15, user)

    def test_out_decreases_stock(self, product):
        move(product, "OUT", 4)
        product.refresh_from_db()
        assert product.quantity == 6

    def test_out_exact_stock_reaches_zero(self, product):
        move(product, "OUT", 10)
        product.refresh_from_db()
        assert product.quantity == 0

    def test_out_more_than_stock_rejected_and_nothing_saved(self, product):
        with pytest.raises(StockError, match="Insufficient stock"):
            move(product, "OUT", 11)
        product.refresh_from_db()
        assert product.quantity == 10
        assert StockMovement.objects.count() == 0

    def test_sequence_never_goes_negative(self, product):
        move(product, "OUT", 7)
        with pytest.raises(StockError):
            move(product, "OUT", 4)
        product.refresh_from_db()
        assert product.quantity == 3

    def test_adjust_sets_absolute_level(self, product):
        m = move(product, "ADJUST", 42)
        product.refresh_from_db()
        assert product.quantity == 42 and m.quantity_before == 10

    def test_adjust_to_zero_allowed(self, product):
        move(product, "ADJUST", 0)
        product.refresh_from_db()
        assert product.quantity == 0

    def test_adjust_negative_rejected(self, product):
        with pytest.raises(StockError):
            move(product, "ADJUST", -1)

    @pytest.mark.parametrize("kind", ["IN", "OUT"])
    @pytest.mark.parametrize("qty", [0, -3])
    def test_in_out_need_positive_quantity(self, product, kind, qty):
        with pytest.raises(StockError, match="at least 1"):
            move(product, kind, qty)

    def test_unknown_type_rejected(self, product):
        with pytest.raises(StockError, match="Unknown"):
            move(product, "STEAL", 1)

    def test_non_integer_rejected(self, product):
        with pytest.raises(StockError):
            move(product, "IN", 1.5)
        with pytest.raises(StockError):
            move(product, "IN", True)

    def test_inactive_product_rejected(self, product):
        product.is_active = False
        product.save()
        with pytest.raises(StockError, match="inactive"):
            move(product, "IN", 1)

    def test_missing_product(self, db):
        with pytest.raises(StockError, match="does not exist"):
            apply_movement(product_id=99999, movement_type="IN", quantity=1)
