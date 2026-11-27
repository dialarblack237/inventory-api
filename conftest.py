import pytest
from rest_framework.test import APIClient

from inventory.models import Category, Product


@pytest.fixture
def user(django_user_model):
    return django_user_model.objects.create_user("alice", "alice@example.com", "S3cretpass!")


@pytest.fixture
def staff(django_user_model):
    return django_user_model.objects.create_user("boss", "boss@example.com", "S3cretpass!", is_staff=True)


@pytest.fixture
def anon():
    return APIClient()


@pytest.fixture
def api(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


@pytest.fixture
def staff_api(staff):
    c = APIClient()
    c.force_authenticate(staff)
    return c


@pytest.fixture
def category(db):
    return Category.objects.create(name="Tools")


@pytest.fixture
def product(category):
    return Product.objects.create(sku="HAM-001", name="Hammer", category=category, price="12.50", quantity=10, low_stock_threshold=3)
