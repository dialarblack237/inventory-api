"""Business rules for stock changes. Every stock change goes through apply_movement()."""
from django.db import transaction

from .models import Product, StockMovement


class StockError(Exception):
    """Raised when a movement would break an inventory rule."""


def apply_movement(*, product_id, movement_type, quantity, user=None, note=""):
    """Apply a stock movement atomically and return the saved StockMovement.

    Rules:
      * IN adds `quantity` (>= 1); OUT removes `quantity` (>= 1).
      * ADJUST sets stock to `quantity` (>= 0), e.g. after a physical count.
      * Stock can never become negative; the movement is rejected (nothing saved).
      * Inactive products cannot be moved.
    The product row is locked (select_for_update; a no-op on SQLite) so concurrent
    OUT requests cannot oversell on PostgreSQL.
    """
    if movement_type not in StockMovement.Type.values:
        raise StockError(f"Unknown movement type '{movement_type}'.")
    if not isinstance(quantity, int) or isinstance(quantity, bool):
        raise StockError("Quantity must be an integer.")
    if movement_type == StockMovement.Type.ADJUST:
        if quantity < 0:
            raise StockError("Adjusted stock level cannot be negative.")
    elif quantity < 1:
        raise StockError("Quantity must be at least 1.")

    with transaction.atomic():
        try:
            product = Product.objects.select_for_update().get(pk=product_id)
        except Product.DoesNotExist:
            raise StockError("Product does not exist.")
        if not product.is_active:
            raise StockError("Cannot move stock of an inactive product.")

        before = product.quantity
        if movement_type == StockMovement.Type.IN:
            after = before + quantity
        elif movement_type == StockMovement.Type.OUT:
            after = before - quantity
            if after < 0:
                raise StockError(f"Insufficient stock: {before} available, {quantity} requested.")
        else:
            after = quantity

        product.quantity = after
        product.save(update_fields=["quantity", "updated_at"])
        return StockMovement.objects.create(
            product=product,
            movement_type=movement_type,
            quantity=quantity,
            quantity_before=before,
            quantity_after=after,
            note=note,
            created_by=user,
        )
