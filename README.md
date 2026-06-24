# Restaurant Management System

A Django REST API for managing restaurant operations: menu, orders, tables, reservations, inventory, and reporting.

## Features

- **Menu** — browse categories and menu items with ingredient details
- **Orders** — place dine-in or takeout orders with automatic tax calculation
- **Order workflow** — pending → preparing → ready → served → completed (inventory deducted on completion)
- **Tables** — track availability, capacity, and status
- **Reservations** — book tables with overlap detection and capacity validation
- **Inventory** — track stock levels with auto-deduction when orders complete
- **Reporting** — daily sales summary and low-stock alerts
- **Admin panel** — full Django admin for staff to manage all data
- **Authentication** — token-based API auth for staff endpoints

## Quick Start

```powershell
cd C:\Users\sidhu\PROJECTS\restaurant-management
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
python manage.py migrate
python manage.py seed_restaurant
python manage.py runserver
```

- **Admin panel:** http://127.0.0.1:8000/admin/ (login: `admin` / `admin123`)
- **API base:** http://127.0.0.1:8000/api/

## API Endpoints

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| POST | `/api/auth/register/` | No | Create staff account |
| POST | `/api/auth/login/` | No | Get auth token |
| GET | `/api/menu/` | No | List available menu items |
| GET | `/api/menu/{id}/` | No | Menu item detail with ingredients |
| GET | `/api/tables/` | No | List all tables |
| GET | `/api/tables/availability/` | No | Find available tables for a time slot |
| GET/POST | `/api/reservations/` | POST: Yes | List or create reservations |
| POST | `/api/reservations/{id}/cancel/` | Yes | Cancel a reservation |
| GET/PATCH | `/api/inventory/` | Yes | List or update inventory |
| GET/POST | `/api/orders/` | POST: optional | List or place orders |
| PATCH | `/api/orders/{id}/status/` | Yes | Advance order status |
| GET | `/api/reports/daily-sales/` | Yes | Daily revenue report |
| GET | `/api/reports/stock-alerts/` | Yes | Items at or below reorder level |

## Example Usage

**Login:**

```bash
curl -X POST http://127.0.0.1:8000/api/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"admin123"}'
```

**View menu:**

```bash
curl http://127.0.0.1:8000/api/menu/
```

**Check table availability:**

```bash
curl "http://127.0.0.1:8000/api/tables/availability/?reservation_time=2026-06-25T19:00:00Z&party_size=4&duration_minutes=90"
```

**Create reservation:**

```bash
curl -X POST http://127.0.0.1:8000/api/reservations/ \
  -H "Authorization: Token YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"table":3,"customer_name":"John Smith","customer_phone":"555-1234","party_size":4,"reservation_time":"2026-06-25T19:00:00Z"}'
```

**Place order:**

```bash
curl -X POST http://127.0.0.1:8000/api/orders/ \
  -H "Authorization: Token YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"table_id":3,"order_type":"dine_in","items":[{"menu_item_id":1,"quantity":2},{"menu_item_id":4,"quantity":1}]}'
```

**Complete order (deducts inventory, frees table):**

```bash
curl -X PATCH http://127.0.0.1:8000/api/orders/1/status/ \
  -H "Authorization: Token YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"status":"preparing"}'
```

Status flow: `pending` → `preparing` → `ready` → `served` → `completed`

**Daily sales report:**

```bash
curl "http://127.0.0.1:8000/api/reports/daily-sales/?date=2026-06-25" \
  -H "Authorization: Token YOUR_TOKEN"
```

**Stock alerts:**

```bash
curl http://127.0.0.1:8000/api/reports/stock-alerts/ \
  -H "Authorization: Token YOUR_TOKEN"
```

## Business Logic

- **Order processing** — validates menu availability and inventory before accepting; calculates subtotal, tax (8%), and total
- **Table availability** — checks maintenance status, party size vs capacity, reservation overlaps, and active orders
- **Inventory auto-update** — ingredients are deducted from stock when an order reaches `completed` status
- **Reservation conflicts** — prevents double-booking using time-window overlap detection

## PostgreSQL

Set these in `.env` to use PostgreSQL instead of SQLite:

```
DB_ENGINE=postgresql
DB_NAME=restaurant_management
DB_USER=postgres
DB_PASSWORD=postgres
DB_HOST=localhost
DB_PORT=5432
```

Then run `python manage.py migrate`.

## Project Structure

```
restaurant-management/
├── config/              # Django project settings
├── restaurant/          # Main app (models, views, services)
│   ├── models.py        # Menu, Table, Order, Reservation, Inventory
│   ├── services.py      # Business logic layer
│   ├── serializers.py
│   ├── views.py
│   └── admin.py         # Admin panel configuration
├── manage.py
└── requirements.txt
```

## Running Tests

```powershell
python manage.py test restaurant
```
