# 🏦 Plaid Transaction Pipeline

> 🚧 In progress — estimated completion Q3 2026

A production-grade financial data pipeline that ingests Plaid webhook events, processes transactions through a configurable rules engine, and exposes enriched data via a secure multi-tenant REST API — deployed on AWS.

---

## What it does

Most financial apps pull transaction data on demand — slow, fragile, and hard to scale. This system flips that model: transactions are processed **asynchronously the moment they happen**, so every API query is instant regardless of volume.

```
User's bank → Plaid webhook → AWS SQS → Async workers → Rules engine → PostgreSQL → REST API
```

By the time a client requests data, every transaction has already been normalized, deduplicated, and evaluated against configurable business rules.

---

## Business flow

```
1. User connects their bank account via Plaid
2. A transaction occurs → Plaid notifies the system instantly via webhook
3. System validates, cleans, and queues the event
4. Async worker picks up the job and normalizes the transaction
5. Rules engine evaluates: categorize, flag, or alert
6. Enriched result stored in PostgreSQL
7. Available instantly via REST API — no processing at query time
```

**Example rule:** "Flag any transaction over $500 from an uncategorized merchant"
→ Defined once via API, applied automatically to every transaction across all users.

---

## Architecture

```
                        ┌──────────────────────────────────────────────┐
                        │                    AWS                        │
                        │                                               │
Plaid Webhook ──────▶  Ingestion layer  ──▶  SQS Queue                 │
                        │  (validate +         │                        │
                        │   enqueue)           ▼                        │
                        │               Async workers                   │
                        │                     │                         │
                        │           ┌─────────┴──────────┐              │
                        │           ▼                    ▼              │
                        │     Rules engine          PostgreSQL           │
                        │     (categorize,     ◀──  (RDS)              │
                        │      flag, alert)         │                   │
                        │           │                ▼                  │
                        │           └──────▶   REST API                 │
                        │                     (JWT + multi-tenant)      │
                        │                          │                    │
                        │                     Grafana dashboard         │
                        └──────────────────────────────────────────────┘
```

---

## Tech stack

| Layer | Technology |
|---|---|
| Language | Python 3.11 |
| API framework | FastAPI |
| Database | PostgreSQL (AWS RDS) |
| Migrations | Alembic |
| Queue | AWS SQS |
| Deployment | AWS EC2 |
| Auth | JWT (multi-tenant) |
| Observability | Structured logging + Grafana |
| Financial data | Plaid Sandbox API |
| AWS SDK | boto3 |

---

## Key features

**Configurable rules engine**
Rules live in the database as structured definitions — no code changes needed to add or modify business logic. Each rule defines a condition and an action:
- Condition: `amount > 500`, `category = travel`, `merchant_name = unknown`
- Action: `flag`, `categorize`, `alert`

**Multi-tenancy**
Every resource is scoped to a tenant. Row-level isolation enforced at the database layer — one user can never access another tenant's data.

**Async processing with retry logic**
Failed jobs are re-queued with exponential backoff. Every webhook event is persisted before processing — no data loss on worker failure.

**Full audit trail**
Every rule evaluated against every transaction is logged in `rule_results` — complete observability into why a transaction was flagged.

**Structured logging**
JSON-formatted logs throughout, designed for ingestion into CloudWatch or any log aggregation system.

---
# Design Decisions

## Data Model & Design Decisions

The pipeline is built around 7 tables:

```
tenants → users → plaid_items → webhook_events → transactions → rule_results ← rules
```

### Multi-tenant isolation

Every tenant-owned table (`users`, `plaid_items`, `transactions`, `rules`) carries an
indexed `tenant_id` foreign key. All API queries filter by the tenant ID extracted from
the JWT, so no request can ever read another tenant's data. A composite index on
`transactions (tenant_id, date)` keeps the most common query — a tenant listing its
transactions by date — fast as data grows.

### Webhook reliability & async processing

Incoming Plaid webhooks are persisted to `webhook_events` *before* any processing
happens, then queued to AWS SQS. Each event tracks a status lifecycle
(`received → queued → processing → processed | failed`), an `attempts` counter used by
the worker's exponential backoff retry logic, and an `error_message` for failed events.
A composite index on `(status, created_at)` lets the worker efficiently find unprocessed
events. Because the raw payload is stored as JSONB, any event can be replayed — a worker
crash never loses data.

### Idempotency

Webhooks can be delivered more than once and workers can retry. Two unique constraints
make reprocessing safe:

- `transactions.plaid_transaction_id` — a retried webhook can't insert duplicate
  transactions.
- `rule_results (rule_id, transaction_id)` — re-running rule evaluation can't create
  duplicate results.

### Configurable rules engine with audit trail

Rules are stored as data, not code: `conditions` and `action` are JSONB documents that
tenants manage via the API, so flagging/categorization logic changes without a deploy.
Each evaluation writes a `rule_results` row containing a `rule_snapshot` — a frozen copy
of the rule as it existed at evaluation time. Even if a tenant later edits or deletes a
rule, the audit trail shows exactly which logic produced each result.

### Security note

Plaid `access_token` values are stored in plaintext because this project targets the
Plaid Sandbox. In production these would be encrypted at rest (e.g. AWS KMS envelope
encryption or pgcrypto) and never returned by the API.

---

## Data model

```
tenants
  └── users
        └── plaid_items
              └── webhook_events
                    └── transactions
                          └── rule_results ←── rules
```

| Table | Purpose |
|---|---|
| `tenants` | Top-level organization — every resource scoped here |
| `users` | Belong to a tenant, own Plaid connections |
| `plaid_items` | A user's linked bank account via Plaid |
| `webhook_events` | Raw Plaid payloads — persisted immediately for durability |
| `transactions` | Normalized, deduplicated output of the transformation layer |
| `rules` | Configurable business logic definitions, scoped per tenant |
| `rule_results` | Audit log of every rule evaluation per transaction |

---

## API endpoints

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/auth/register` | Register a new tenant + admin user |
| `POST` | `/auth/login` | Obtain JWT token |
| `POST` | `/webhooks/plaid` | Plaid webhook receiver |
| `GET` | `/transactions` | List transactions (filterable by status, amount, date) |
| `GET` | `/transactions/{id}` | Get single transaction with rule results |
| `GET` | `/transactions/flagged` | List flagged transactions |
| `GET` | `/rules` | List active rules for tenant |
| `POST` | `/rules` | Create a new rule |
| `PUT` | `/rules/{id}` | Update a rule |
| `DELETE` | `/rules/{id}` | Delete a rule |

Full interactive docs available at `/docs` (Swagger UI) when running locally or on the live deployment.

---

## Getting started

### Prerequisites
- Python 3.11+
- PostgreSQL
- AWS account (for SQS + EC2 + RDS in production)
- Plaid developer account (sandbox is free at [dashboard.plaid.com](https://dashboard.plaid.com))

### Local setup

```bash
# Clone the repo
git clone https://github.com/yourusername/plaid-transaction-pipeline.git
cd plaid-transaction-pipeline

# Create virtual environment
python -m venv venv

# Activate it
source venv/bin/activate    # Mac/Linux
venv\Scripts\activate       # Windows

# Install dependencies
pip install -r requirements.txt

# Copy environment variables
cp .env.example .env
# Fill in your Plaid sandbox credentials, DB connection string, JWT secret

# Run database migrations
alembic upgrade head

# Start the API
uvicorn app.main:app --reload

# In a separate terminal, start the worker
python -m app.worker
```

API docs available at `http://localhost:8000/docs`

### Environment variables

```bash
# Database
DATABASE_URL=postgresql://user:password@localhost/plaid_pipeline

# Auth
JWT_SECRET=your-secret-key
JWT_ALGORITHM=HS256
JWT_EXPIRY_MINUTES=60

# Plaid
PLAID_CLIENT_ID=your-plaid-client-id
PLAID_SECRET=your-plaid-sandbox-secret
PLAID_ENV=sandbox

# AWS
AWS_ACCESS_KEY_ID=your-key
AWS_SECRET_ACCESS_KEY=your-secret
AWS_REGION=us-east-1
SQS_QUEUE_URL=your-queue-url
```

---

## Project structure

```
plaid-transaction-pipeline/
├── app/
│   ├── main.py                  # FastAPI app entrypoint
│   ├── worker.py                # SQS consumer + job processor
│   ├── api/
│   │   ├── auth.py              # JWT auth endpoints
│   │   ├── transactions.py      # Transaction endpoints
│   │   └── rules.py             # Rules engine endpoints
│   ├── models/                  # SQLAlchemy models
│   ├── schemas/                 # Pydantic request/response schemas
│   ├── services/
│   │   ├── plaid.py             # Plaid webhook handling + validation
│   │   ├── rules_engine.py      # Rule evaluation logic
│   │   └── queue.py             # SQS producer/consumer
│   └── db/
│       ├── database.py          # DB connection + session
│       └── migrations/          # Alembic migrations
├── scripts/
│   └── seed_webhooks.py         # Demo seed script for Grafana demo
├── tests/
├── .env.example                 # Environment variable template
├── requirements.txt             # Python dependencies
└── README.md
```

---

## Demo

> 🎥 Demo video coming soon

The demo uses a seed script to simulate live Plaid webhook events, showing transactions flowing through the pipeline and rules firing in real time via a Grafana dashboard.

```bash
# Simulate live Plaid webhooks for demo purposes
python scripts/seed_webhooks.py
```

---

## Deployment

Deployed on AWS EC2 with PostgreSQL on RDS and SQS for the job queue.

- EC2 runs the FastAPI app and async worker
- RDS hosts the PostgreSQL database
- SQS manages the job queue with dead letter queue for failed jobs
- Grafana connects directly to RDS for the live dashboard

```bash
# Deployment scripts coming soon
```

---

## Design decisions

**Why async over sync processing**
Separating ingestion from processing means the API is never blocked by Plaid response times or rule evaluation latency. A spike in webhooks queues up gracefully instead of timing out.

**Why SQS over Redis**
Managed, durable, and natively integrates with AWS infrastructure. No additional service to operate. Messages are persisted by AWS — no data loss if the worker crashes.

**Why rules in the database**
Makes the system configurable without deployments. A tenant can change their flagging logic via an API call. Rules are versioned and auditable.

**Why multi-tenancy at the DB layer**
Row-level isolation enforced in PostgreSQL is more reliable than application-level filtering — it cannot be accidentally bypassed by a missing `WHERE` clause.

**Why FastAPI**
Built-in Swagger UI at `/docs` with zero configuration. Async-native, which pairs naturally with the queue-based architecture. Pydantic validation on all inputs.

---

## Author

Built by [Your Name] — [LinkedIn](https://linkedin.com/in/yourprofile) · [GitHub](https://github.com/yourusername)
