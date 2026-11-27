# inventory-api

A REST API for managing products, categories and stock movements, with a hard rule that stock can never go negative.

![Python](https://img.shields.io/badge/python-3.13-blue)
![Django REST Framework](https://img.shields.io/badge/DRF-3.18-a30000)
![OpenAPI](https://img.shields.io/badge/OpenAPI-3-6ba539)
![License](https://img.shields.io/badge/license-MIT-green)
![CI](https://img.shields.io/badge/CI-GitHub%20Actions-lightgrey)

## Features

- JWT authentication (access + refresh tokens) and a registration endpoint
- Categories and products with CRUD, unique case-normalised SKUs and per-product low-stock thresholds
- Stock movements `IN`, `OUT` and `ADJUST` kept as an append-only ledger (before/after quantities and user recorded)
- Stock can never go negative: enforced in the service layer (atomic, row-locked) and by a database CHECK constraint
- Pagination, filtering (category, active, price range, low stock, dates), search and ordering
- Dedicated low-stock endpoint
- OpenAPI 3 schema with Swagger UI and ReDoc (drf-spectacular)
- SQLite by default, PostgreSQL via `DATABASE_URL`

## Tech Stack

Python 3.13, Django 5.2, Django REST Framework, djangorestframework-simplejwt, django-filter, drf-spectacular, dj-database-url, psycopg 3, WhiteNoise, Gunicorn, pytest + pytest-django.

## Project Structure

```
inventory-api/
├── accounts/            # registration endpoint
├── config/              # settings, urls, wsgi, test settings
├── inventory/
│   ├── models.py        # Category, Product, StockMovement
│   ├── services.py      # apply_movement(): the never-negative rule
│   ├── serializers.py, views.py, filters.py, permissions.py
│   └── tests/
├── docs/architecture.md
├── Dockerfile, docker-compose.yml
└── .github/workflows/ci.yml
```

## Quick Start

```bash
git clone https://github.com/dialarblack237/inventory-api.git
cd inventory-api
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export DJANGO_DEBUG=True        # dev mode: SQLite + built-in insecure key
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Then open http://127.0.0.1:8000/api/docs/ (Swagger UI).

```bash
# register, get a token, create a product, add stock
curl -X POST localhost:8000/api/auth/register/ -H 'Content-Type: application/json' \
  -d '{"username":"dev","email":"dev@example.com","password":"Str0ngPass!word"}'
TOKEN=$(curl -s -X POST localhost:8000/api/auth/token/ -H 'Content-Type: application/json' \
  -d '{"username":"dev","password":"Str0ngPass!word"}' | python -c 'import sys,json;print(json.load(sys.stdin)["access"])')
curl -X POST localhost:8000/api/products/ -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"sku":"HAM-1","name":"Hammer","price":"12.50"}'
curl -X POST localhost:8000/api/movements/ -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"product":1,"movement_type":"IN","quantity":5}'
```

## Configuration

| Variable | Default | Description |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | none (required when `DJANGO_DEBUG` is off) | Django secret key (also signs JWTs) |
| `DJANGO_DEBUG` | `False` | Debug mode |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated hosts |
| `DATABASE_URL` | `sqlite:///db.sqlite3` | e.g. `postgres://user:pass@host:5432/db` |
| `DB_CONN_MAX_AGE` | `60` | Persistent DB connection seconds |
| `JWT_ACCESS_MINUTES` | `30` | Access token lifetime |
| `JWT_REFRESH_DAYS` | `1` | Refresh token lifetime |
| `DJANGO_SECURE_COOKIES` | `True` when not debug | Secure session/CSRF cookies |
| `POSTGRES_PASSWORD` | none | Used by docker-compose only |

See `.env.example`.

## API Endpoints

All endpoints except health, register, token, and docs require `Authorization: Bearer <access token>`.

| Method | Path | Description |
| --- | --- | --- |
| GET | `/api/health/` | Health check (public) |
| POST | `/api/auth/register/` | Create a user (public) |
| POST | `/api/auth/token/` | Obtain access + refresh tokens |
| POST | `/api/auth/token/refresh/` | Refresh access token |
| GET, POST | `/api/categories/` | List (search `name`) / create |
| GET, PUT, PATCH, DELETE | `/api/categories/{id}/` | Detail; delete is staff only, 409 if in use |
| GET, POST | `/api/products/` | List / create. Filters: `category`, `is_active`, `min_price`, `max_price`, `low_stock`; `search` (sku, name); `ordering`; `page`, `page_size` |
| GET, PUT, PATCH, DELETE | `/api/products/{id}/` | Detail; `quantity` is read-only; delete staff only |
| GET | `/api/products/low-stock/` | Active products with `quantity <= low_stock_threshold` |
| GET | `/api/products/{id}/movements/` | Movement history of a product |
| GET, POST | `/api/movements/` | List (filters `product`, `movement_type`, `date_from`, `date_to`) / record a movement |
| GET | `/api/movements/{id}/` | Movement detail (ledger is append-only) |
| GET | `/api/schema/`, `/api/docs/`, `/api/redoc/` | OpenAPI schema, Swagger UI, ReDoc |

Movement semantics: `IN` adds `quantity` (>= 1), `OUT` removes `quantity` (>= 1, rejected with 400 if stock is insufficient), `ADJUST` sets stock to `quantity` (>= 0).

## Running tests

```bash
pip install -r requirements-dev.txt
pytest
```

Tests use in-memory SQLite. The PostgreSQL path is covered only by a settings-parsing test; it was not run against a live PostgreSQL server.

## Docker

```bash
export DJANGO_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(50))')"
export POSTGRES_PASSWORD="$(python -c 'import secrets; print(secrets.token_urlsafe(24))')"
docker compose up --build
```

Note: the Dockerfile and docker-compose.yml were written but **not run** in the build workspace (no Docker daemon was available). Treat them as untested.

## Roadmap

- Per-user roles (read-only vs. manager)
- Warehouses / locations and stock transfers
- CSV import/export
- Low-stock e-mail or webhook notifications
- Concurrency tests against PostgreSQL

## Author

Alvares Arcel DIFFOUO - [github.com/dialarblack237](https://github.com/dialarblack237)

Licensed under the MIT License.
