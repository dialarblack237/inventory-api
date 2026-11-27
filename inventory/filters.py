import django_filters

from .models import Product, StockMovement


class ProductFilter(django_filters.FilterSet):
    min_price = django_filters.NumberFilter(field_name="price", lookup_expr="gte")
    max_price = django_filters.NumberFilter(field_name="price", lookup_expr="lte")
    low_stock = django_filters.BooleanFilter(method="filter_low_stock", help_text="true: only low-stock products")

    class Meta:
        model = Product
        fields = ["category", "is_active"]

    def filter_low_stock(self, queryset, name, value):
        low = queryset.low_stock()
        if value:
            return low
        return queryset.exclude(pk__in=low.values("pk"))


class StockMovementFilter(django_filters.FilterSet):
    date_from = django_filters.DateFilter(field_name="created_at", lookup_expr="date__gte")
    date_to = django_filters.DateFilter(field_name="created_at", lookup_expr="date__lte")

    class Meta:
        model = StockMovement
        fields = ["product", "movement_type"]
