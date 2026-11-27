from rest_framework import serializers

from .models import Category, Product, StockMovement
from .services import StockError, apply_movement


class CategorySerializer(serializers.ModelSerializer):
    product_count = serializers.IntegerField(source="products.count", read_only=True)

    class Meta:
        model = Category
        fields = ("id", "name", "description", "product_count", "created_at")
        read_only_fields = ("id", "created_at")

    def validate_name(self, value):
        return value.strip()


class ProductSerializer(serializers.ModelSerializer):
    is_low_stock = serializers.BooleanField(read_only=True)

    class Meta:
        model = Product
        fields = (
            "id", "sku", "name", "description", "category", "price", "quantity",
            "low_stock_threshold", "is_low_stock", "is_active", "created_at", "updated_at",
        )
        # Stock is changed only through /api/movements/ so it always has an audit trail.
        read_only_fields = ("id", "quantity", "created_at", "updated_at")
        # Uniqueness is checked in validate_sku, after normalising to upper case.
        extra_kwargs = {"sku": {"validators": []}}

    def validate_sku(self, value):
        value = value.strip().upper()
        if not value:
            raise serializers.ValidationError("SKU cannot be blank.")
        clash = Product.objects.filter(sku=value)
        if self.instance is not None:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError("A product with this SKU already exists.")
        return value

    def validate_price(self, value):
        if value < 0:
            raise serializers.ValidationError("Price cannot be negative.")
        return value


class StockMovementSerializer(serializers.ModelSerializer):
    class Meta:
        model = StockMovement
        fields = (
            "id", "product", "movement_type", "quantity", "quantity_before",
            "quantity_after", "note", "created_by", "created_at",
        )
        read_only_fields = ("id", "quantity_before", "quantity_after", "created_by", "created_at")

    def validate(self, attrs):
        # Quantity bounds are checked here for a clean 400; services re-check them.
        if attrs["movement_type"] == StockMovement.Type.ADJUST:
            if attrs["quantity"] < 0:
                raise serializers.ValidationError({"quantity": "Adjusted stock level cannot be negative."})
        elif attrs["quantity"] < 1:
            raise serializers.ValidationError({"quantity": "Quantity must be at least 1."})
        return attrs

    def create(self, validated_data):
        try:
            return apply_movement(
                product_id=validated_data["product"].pk,
                movement_type=validated_data["movement_type"],
                quantity=validated_data["quantity"],
                note=validated_data.get("note", ""),
                user=self.context["request"].user,
            )
        except StockError as exc:
            raise serializers.ValidationError({"detail": str(exc)})
