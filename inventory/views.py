from django.db.models import ProtectedError
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .filters import ProductFilter, StockMovementFilter
from .models import Category, Product, StockMovement
from .permissions import IsStaffOrReadWrite
from .serializers import CategorySerializer, ProductSerializer, StockMovementSerializer


class ProtectedDeleteMixin:
    """Return 409 instead of 500 when a PROTECTed row is referenced."""

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response(
                {"detail": "Cannot delete: other records (products or stock movements) reference it."},
                status=status.HTTP_409_CONFLICT,
            )


class CategoryViewSet(ProtectedDeleteMixin, viewsets.ModelViewSet):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    permission_classes = [IsStaffOrReadWrite]
    search_fields = ["name", "description"]
    ordering_fields = ["name", "created_at"]


class ProductViewSet(ProtectedDeleteMixin, viewsets.ModelViewSet):
    queryset = Product.objects.select_related("category")
    serializer_class = ProductSerializer
    permission_classes = [IsStaffOrReadWrite]
    filterset_class = ProductFilter
    search_fields = ["sku", "name", "description"]
    ordering_fields = ["name", "sku", "price", "quantity", "created_at"]

    @extend_schema(responses=ProductSerializer(many=True))
    @action(detail=False, methods=["get"], url_path="low-stock")
    def low_stock(self, request):
        """Active products at or below their low-stock threshold (lowest stock first)."""
        qs = self.filter_queryset(self.get_queryset().low_stock()).order_by("quantity", "name")
        page = self.paginate_queryset(qs)
        return self.get_paginated_response(self.get_serializer(page, many=True).data)

    @extend_schema(responses=StockMovementSerializer(many=True))
    @action(detail=True, methods=["get"])
    def movements(self, request, pk=None):
        """Movement history of one product."""
        product = self.get_object()
        qs = product.movements.all()
        page = self.paginate_queryset(qs)
        return self.get_paginated_response(StockMovementSerializer(page, many=True).data)


class StockMovementViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Movements are an append-only ledger: create and read only."""

    queryset = StockMovement.objects.select_related("product")
    serializer_class = StockMovementSerializer
    filterset_class = StockMovementFilter
    search_fields = ["note", "product__sku", "product__name"]
    ordering_fields = ["created_at", "quantity"]
