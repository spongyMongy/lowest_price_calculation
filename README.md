# Lowest Price Service — Gall & Gall

A production-ready microservice that computes the **lowest price per article** over a configurable lookback window (default: 30 days), considering both regular prices and active promotional prices.

Built with **FastAPI · PostgreSQL · Redis · Docker Compose**.

---

## Table of Contents

1. [Overview](#overview)
2. [Architecture](#architecture)
3. [Project Structure](#project-structure)
4. [Running Locally](#running-locally)
5. [API Reference](#api-reference)
6. [Caching Strategy](#caching-strategy)
7. [Design Decisions & Edge Cases](#design-decisions--edge-cases)
8. [Future Architectural Roadmap](#future-architectural-roadmap)

---

## Overview

New EU legislation requires retailers to display the lowest price of each article over the past 30 days. This service:

- Ingests regular prices (`prices.csv`) and promotions (`promos.csv`) from legacy systems.
- Exposes two REST endpoints to retrieve the lowest price per article.
- Caches results in Redis for sub-millisecond response times.
- Follows **SOLID** principles with a modular, service-oriented architecture.

---

## Architecture

```
┌──────────────┐        ┌────────────────────┐        ┌───────────────┐
│   API Client │──────▶ │  FastAPI (Uvicorn)  │──────▶ │   PostgreSQL  │
└──────────────┘        │  (Modular Routers)  │        │ (DISTINCT ON) │
                        │                    │◀──────  └───────────────┘
                        │   Service Layer    │  cache
                        │(Logic/Ingestion)   │──────▶  ┌───────────────┐
                        └────────────────────┘         │     Redis     │
                                                        └───────────────┘
```

---

## Project Structure

```
.
├── api/               # API Routers (prices, admin, auth)
├── services/          # Business Logic (PriceService, IngestionService)
├── main.py            # FastAPI Entry point
├── schemas.py         # Pydantic models (API & CSV mapping)
├── orm_models.py      # SQLAlchemy models
├── database.py        # Database connection & Session management
├── auth.py            # JWT & Identity logic
├── config.py          # Environment settings
├── Dockerfile
├── docker-compose.yml
├── Makefile           # Dev automation (setup, build, test)
└── requirements.txt
```

---

## Running Locally

### Prerequisites
- [Docker](https://www.docker.com/) + [Docker Compose](https://docs.docker.com/compose/) v2

### Steps

```bash
# 1. Build and Start Services
make build
make up

# 2. Seed Data (Admin Auth Required)
make seed
```
Or use terminal directly.
```
docker compose up --build   

```

The API is available at `http://localhost:8000`. Interactive docs: `/docs`.

For the sake of this small task use the defined credentials:

Username: admin

Password: gallgall-secret

Call the /seed Endpoint first to ingest the data. Then other Endpoints can be used.



---

## API Reference

### `GET /prices/lowest/{article_id}`
Return the lowest price for a single article.

### `GET /prices/lowest`
Return the lowest price for **all articles**.

### `POST /admin/seed`
Manually trigger CSV ingestion. (Requires JWT Auth).

---

## Design Decisions & Edge Cases

### Database Optimization (`DISTINCT ON`)
We use Postgres-specific `DISTINCT ON (article_id)` in the query layer. This moves the deduplication and tie-breaking logic (lowest price, then most recent start date) directly to the database engine, ensuring O(log N) or O(N) performance instead of O(N log N) in Python memory.

### Cache Invalidation
Instead of `flushdb()`, the service uses `pattern-based deletion` (`lp:*`). This ensures that if the Redis instance is shared with other microservices, their data remains untouched during a re-seed.

### Active Prices
Records with `NULL` end dates are treated as "Active" and are correctly considered in the 30-day lookback window if their `start_date` falls within the period.

---

## Future Architectural Roadmap

### 1. Real-time Ingestion (Kafka)
As we move away from legacy CSV files, we will implement a Kafka consumer. Every price change in the ERP will emit an event that our service consumes to update the PostgreSQL store and invalidate the specific cache key instantly.

### 2. Materialized Views
For the "All Articles" endpoint, as the catalog grows to millions of items, we will implement a **Materialized View** in Postgres that pre-calculates the lowest 30-day price. We can refresh this concurrently every hour to keep the API ultra-fast without complex Redis warming logic.

### 3. Change Data Capture (CDC)
Using tools like **Debezium**, we can monitor database changes to automatically trigger cache invalidations, ensuring perfect consistency between the DB and Redis without manual logic in the service layer.

### 4. Distributed Tracing
Integrate **OpenTelemetry** with Jaeger to monitor latency across the API, Service, and Database layers, which is critical for identifying bottlenecks in a Supply Chain data pipeline.
