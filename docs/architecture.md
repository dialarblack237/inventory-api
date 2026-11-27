# Architecture

A single Django project (`config`) with two apps, exposing a JSON API through Django REST Framework.

- `accounts` - public registration endpoint (always creates non-staff users).
- `inventory` - `Category`, `Product`, `StockMovement`, serializers, viewsets, filters and the stock service.
- JWT auth via djangorestframework-simplejwt (`/api/auth/token/`); every inventory endpoint requires a valid access token.

## Stock rule: never negative

1. `Product.quantity` is read-only in the API. The only way to change it is `inventory.services.apply_movement()`.
2. `apply_movement` runs in a transaction, locks the product row (`select_for_update`, effective on PostgreSQL; SQLite serialises writes anyway), computes the new level and rejects the movement with a 400 if it would be below zero. Nothing is saved on rejection.
3. A database `CHECK (quantity >= 0)` constraint (plus `PositiveIntegerField`) is a last line of defence.

Movement types: `IN` adds, `OUT` removes, `ADJUST` sets the stock to a counted value (>= 0). Each movement stores `quantity_before` / `quantity_after` and the user, forming an append-only ledger (no update or delete through the API or admin).

## Permissions

| Action | Who |
| --- | --- |
| Read, create, update | any authenticated user |
| Delete product / category | staff only |
| Delete a product or category that is referenced | rejected with 409 (PROTECT) |

## Low stock

A product is low-stock when it is active and `quantity <= low_stock_threshold` (per-product threshold). Available as `GET /api/products/low-stock/` and as the `?low_stock=true|false` filter.

## Configuration and database

`DATABASE_URL` is parsed by dj-database-url: SQLite by default, PostgreSQL (psycopg 3) in production. Tests always use in-memory SQLite (`config/settings_test.py`).
The production Postgres path is exercised only through a settings-parsing test; no live PostgreSQL run was done in the build workspace.

## API docs

drf-spectacular generates the OpenAPI 3 schema at `/api/schema/`, with Swagger UI at `/api/docs/` and ReDoc at `/api/redoc/`.
