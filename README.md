<div align="center">

# n8n WooCommerce Supplier Price Sync

**Automated WooCommerce supplier price and stock sync with live ECB currency conversion, feed corruption blocking, margin-floor protection, and 1-click snapshot rollback.**

[![n8n](https://img.shields.io/badge/n8n-2.49.6-EA4B71?style=for-the-badge&logo=n8n&logoColor=white)](https://n8n.io/)
[![WooCommerce](https://img.shields.io/badge/WooCommerce-REST%20v3-96588A?style=for-the-badge&logo=woocommerce&logoColor=white)](https://woocommerce.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16.8-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![MinIO](https://img.shields.io/badge/MinIO-Snapshots-C72E49?style=for-the-badge&logo=minio&logoColor=white)](https://min.io/)
[![Self-Hosted](https://img.shields.io/badge/$0%2Fmo-Self--Hosted-16A34A?style=for-the-badge)](docker-compose.yml)
[![MIT License](https://img.shields.io/badge/License-MIT-0F172A?style=for-the-badge)](LICENSE)

</div>

## The Problem It Solves

Importing raw supplier CSV or PDF price lists directly into WooCommerce is one typo away from setting a $200 product to $0.00 or wiping out half your catalog when a distributor emails a truncated export. Store owners frequently compare horror stories and guardrails in [r/woocommerce: How do you safely update WooCommerce prices when supplier feeds change?](https://www.reddit.com/r/woocommerce/comments/1q6d2s5/how_do_you_safely_update_woocommerce_prices_when/) and [r/woocommerce: Keeping store catalogs in sync safely](https://www.reddit.com/r/woocommerce/comments/1qvizw5/trying_to_keep_woo_and_shopify_in_sync_without/).

This workflow ingests CSV and PDF price sheets from email or webhook, converts foreign currencies using live European Central Bank rates (Frankfurter API), aborts corrupted feeds before touching WooCommerce, flags margin breaches and sudden cost spikes for human review, snapshots live catalog prices to MinIO before pushing, and supports 1-click rollback.

## How It Works

```mermaid
flowchart TD
    A["Supplier Email (IMAP) or Webhook Upload"] --> B["Parse CSV or PDF via doc-parser + Live ECB FX Conversion"]
    B --> C{"Feed Sanity Gate"}
    C -->|">20% Row Drop or >5% Bad Prices"| D["Abort Batch with Zero WooCommerce Writes"]
    C -->|"Feed Healthy"| E["Diff Against WooCommerce Catalog and Margin Floors"]
    E --> F["Archive Diff CSV to MinIO and Request Human Approval"]
    F -->|"Approve Safe Only or Approve All"| G["Snapshot Current WooCommerce Prices to MinIO"]
    G --> H["Push Only regular_price & stock_quantity with 429 Retries"]
    H --> I["1-Click Rollback Endpoint Restores Exact Pre-Update Snapshot"]
```

- **Circuit-breaker sanity gate:** Automatically aborts the entire import with zero catalog writes if a supplier feed drops more than 20% of its rows compared to the previous batch or contains more than 5% invalid/zero prices.
- **Live FX and margin protection:** Converts supplier EUR/GBP costs using the free Frankfurter ECB API, flags >15% cost spikes or margin-floor breaches, and lets merchandisers approve safe SKUs while holding risky ones.
- **Non-destructive batch pushes:** Updates only `regular_price` and `stock_quantity` via WooCommerce REST v3 batch requests (with automatic HTTP 429 retry backoff), never overwriting descriptions, images, or active sale prices.
- **1-click MinIO rollback:** Snapshots every affected SKU before pushing so calling `POST /webhook/p07/rollback` restores exact pre-update `NUMERIC(12,2)` prices and inventory counts in seconds.

## Zero-Cost Stack ($0/month)

| Component | Tool / Image | Role |
| :--- | :--- | :--- |
| Workflow Engine | `docker.n8n.io/n8nio/n8n:2.49.6` | Orchestrates parsing, sanity checks, approvals, pushes, and rollbacks |
| Pricing History | `postgres:16.8-alpine` | Stores supplier column maps, cost history, staged diffs, and snapshots |
| PDF Parser & FX | `./doc-parser` (`pdfplumber`) + Free Frankfurter ECB API | Parses PDF price sheets locally and fetches live FX rates |
| Snapshot Storage | `coollabsio/minio:RELEASE.2025-10-15T17-29-55Z` + `minio/mc` | Archives pre-push JSON catalog snapshots and diff CSVs |
| Mail & Store Mock | `greenmail`, `mailpit`, `./mock-woo`, `./mock-sink` | Local IMAP feed pickup, WooCommerce REST v3 simulator, and alerts |

## Quickstart (5 Minutes on Localhost)

```bash
git clone https://github.com/ameer-agent-dev/n8n-woocommerce-supplier-price-sync.git
cd n8n-woocommerce-supplier-price-sync
cp .env.example .env
docker compose up -d --build
```

Open `http://localhost:5678`, create a Personal API Key (`Settings -> n8n API`), set `N8N_API_KEY` in `.env`, and import all four linked workflows:

```bash
python3 scripts/import_and_link.py
```

Bind your `Postgres`, `MinIO S3`, and `IMAP` credentials in n8n and trigger a sample feed at `POST http://localhost:5678/webhook/p07/ingest`.

## Included Workflows & Client Deployment

| Workflow File | Display Name | Trigger | Purpose |
| :--- | :--- | :--- | :--- |
| [`00_parent_woo_supplier_feed_orchestrator.json`](workflows/00_parent_woo_supplier_feed_orchestrator.json) | `[WooCommerce Price Sync] 1. Supplier Feed Orchestrator` | IMAP / `POST /webhook/p07/ingest` | Coordinates feed parsing, circuit-breaker aborts, and diff staging |
| [`01_sub_feed_ingest_sanity_gate.json`](workflows/01_sub_feed_ingest_sanity_gate.json) | `[WooCommerce Price Sync] 2. Feed Parser, FX & Sanity Gate` | Sub-workflow | Maps CSV/PDF columns, applies live FX, and blocks corrupt feeds |
| [`02_sub_margin_diff_hitl_staging.json`](workflows/02_sub_margin_diff_hitl_staging.json) | `[WooCommerce Price Sync] 3. Margin Diff & Approval Staging` | Sub-workflow / Webhook / Form | Computes margin diffs, archives CSV to MinIO, and handles approval |
| [`03_sub_transactional_woo_batch_pusher.json`](workflows/03_sub_transactional_woo_batch_pusher.json) | `[WooCommerce Price Sync] 4. Transactional Batch Push & Rollback` | Sub-workflow / Webhook / Error Trigger | Snapshots live prices, pushes batches with retries, and executes rollback |

To deploy for a WooCommerce client on a VPS or n8n Cloud, point `PROJ07_WOO_BASE_URL` at `https://yourstore.com/wp-json/wc/v3` with WooCommerce REST Consumer Key/Secret credentials and configure per-supplier column maps and margin floors in PostgreSQL.

## Testing & License

End-to-end automated verification lives in [`tests/run_tests.py`](tests/run_tests.py), with recorded results in [`tests/TEST_REPORT.md`](tests/TEST_REPORT.md). Released under the [MIT License](LICENSE).
