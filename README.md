<div align="center">

# Multi-Supplier WooCommerce Price-List & Stock-Feed Margin Guard

**100% Deterministic, $0/Month Nested n8n Pricing Guardrail with Live ECB FX Normalization, Corrupted-Feed Circuit-Breaker, HITL Margin-Erosion Staging & 1-Click MinIO Catalog Rollback**

<p>
  <img src="https://img.shields.io/badge/n8n-2.49.6_CE-EA4B71?style=for-the-badge&logo=n8n&logoColor=white" alt="n8n" />
  <img src="https://img.shields.io/badge/WooCommerce-REST_v3-96588A?style=for-the-badge&logo=woocommerce&logoColor=white" alt="WooCommerce" />
  <img src="https://img.shields.io/badge/PostgreSQL-16.8_NUMERIC(12,2)-4169E1?style=for-the-badge&logo=postgresql&logoColor=white" alt="PostgreSQL" />
  <img src="https://img.shields.io/badge/MinIO-S3_Snapshots-C72E49?style=for-the-badge&logo=minio&logoColor=white" alt="MinIO" />
  <img src="https://img.shields.io/badge/Python-pdfplumber_OCR-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python pdfplumber" />
  <img src="https://img.shields.io/badge/Frankfurter-Live_ECB_FX-0F766E?style=for-the-badge&logo=euro&logoColor=white" alt="Frankfurter FX" />
  <img src="https://img.shields.io/badge/Docker-Pinned_Images-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="Docker" />
  <img src="https://img.shields.io/badge/Cost-$0%2Fmonth-16A34A?style=for-the-badge" alt="$0/month" />
  <img src="https://img.shields.io/badge/LLM-Strictly_Omitted_(100%25_Deterministic)-1E293B?style=for-the-badge" alt="Zero LLM" />
</p>

</div>

---

## 1. Real-World Problem & 2025–2026 Evidence

Wholesale and multi-supplier WooCommerce stores routinely receive weekly CSV and PDF price/stock lists in foreign currencies (`EUR`, `GBP`, etc.) from distributors. Blindly importing supplier feeds into WooCommerce carries severe operational risk:

- **Corrupted supplier feeds wipe out live catalogs:** WooCommerce operators on [`r/woocommerce`](https://www.reddit.com/r/woocommerce/comments/1q6d2s5/how_do_you_safely_update_woocommerce_prices_when/) warned that truncated CSVs or broken supplier exports can wipe out products or publish broken prices across 20,000+ SKUs when no row-count circuit-breaker or pre-push rollback snapshot exists.
- **Per-supplier SaaS sync fees spiral out of control:** Merchants on [`r/woocommerce`](https://www.reddit.com/r/woocommerce/comments/1qvizw5/trying_to_keep_woo_and_shopify_in_sync_without/) highlighted how commercial multi-supplier sync tools quickly become cost-prohibitive per supplier feed.

### Novelty Gap vs. Existing `n8n.io/workflows` Templates

| Existing Template | Limitation | How This System Solves It |
| :--- | :--- | :--- |
| **`#12902`** | Requires paid Shopify SaaS | 100% self-hosted WooCommerce REST v3 + open-source stack (`$0/month`) |
| **`#14192` & `#12871`** | Blindly push price rows with no sanity gate, no FX landed-cost normalization, no margin-floor check, and no rollback snapshot | Enforces **>20% row-drop / >5% null-price circuit-breaker**, live **Frankfurter/ECB FX** landed-cost calculation, **>15% cost-spike & <25% margin-floor isolation**, **HITL safe-only approval**, and **1-click MinIO `woo-snapshots` rollback** |

---

## 2. Nested 4-Workflow Architecture

```mermaid
flowchart TD
    IMAP["GreenMail IMAP<br/>(suppliers@local.test)"] --> P0["00 Parent: Woo_Supplier_Feed_Orchestrator<br/>(POST /webhook/p07/ingest + IMAP)"]
    WH["Supplier Feed Webhook<br/>(POST /webhook/p07/ingest)"] --> P0

    P0 --> SUB1["01 Sub-WF: Sub_Feed_Ingest_And_Sanity_Gate"]
    SUB1 --> PG1[("PostgreSQL proj07_woo<br/>supplier_mappings")]
    SUB1 --> FX["Frankfurter / ECB FX API<br/>(https://api.frankfurter.app/latest)"]
    SUB1 --> PDF["Shared Doc-Parser<br/>(pdfplumber on :8001)"]
    SUB1 --> GATE{"Sanity Circuit-Breaker<br/>Row Drop <= 20%?<br/>Null/Zero Prices <= 5%?"}

    GATE -- "FAIL (HTTP 422)" --> ABORT["Record aborted_sanity_gate<br/>Alert Ops Sink (/webhook/p07)<br/>ZERO WooCommerce Writes"]
    GATE -- "PASS" --> SUB2["02 Sub-WF: Sub_Margin_Diff_And_HITL_Staging"]

    SUB2 --> WOO_GET["WooCommerce REST v3<br/>GET /wp-json/wc/v3/products"]
    SUB2 --> PG2[("PostgreSQL proj07_woo<br/>sku_cost_history & staged_price_diffs")]
    SUB2 --> MINIO_DIFF[("MinIO S3: woo-snapshots<br/>diffs/BATCH_diff.csv")]
    SUB2 --> HITL["HITL Approval Gate<br/>POST /webhook/p07/approve<br/>Form /form/p07/approve-form"]

    HITL -- "Abort" --> HITL_ABORT["Mark aborted_hitl<br/>ZERO WooCommerce Writes"]
    HITL -- "Approve Safe Updates Only / Approve All" --> SUB3["03 Sub-WF: Sub_Transactional_Woo_Batch_Pusher"]

    SUB3 --> MINIO_SNAP[("MinIO S3: woo-snapshots<br/>snapshots/SNAP-BATCH.json")]
    SUB3 --> WOO_BATCH["WooCommerce REST v3<br/>POST /wp-json/wc/v3/products/batch<br/>(ONLY regular_price & stock_quantity)"]
    WOO_BATCH -- "429 / 5xx" --> RETRY["Exponential Backoff Retries<br/>& Error Trigger Handler"]

    RB["1-Click Rollback<br/>POST /webhook/p07/rollback"] --> SUB3
    MINIO_SNAP -. "Download Exact Pre-Update JSON" .-> RB
```

### Batch & Diff State Machine

```mermaid
stateDiagram-v2
    [*] --> Ingested : IMAP or POST /webhook/p07/ingest
    Ingested --> AbortedSanityGate : Row drop > 20% OR Null/Zero price > 5%
    AbortedSanityGate --> [*] : HTTP 422 + Alert (0 Woo Writes)

    Ingested --> StagedPendingHITL : FX Normalized + Diff CSV Archived to MinIO
    StagedPendingHITL --> AbortedHITL : Decision = Abort
    AbortedHITL --> [*] : 0 Woo Writes

    StagedPendingHITL --> PrePushSnapshot : Decision = Approve Safe Only / Approve All
    PrePushSnapshot --> PushedSafeOnly : MinIO Snapshot Saved + Safe SKUs Pushed
    PrePushSnapshot --> PushedAll : MinIO Snapshot Saved + All SKUs Pushed
    PrePushSnapshot --> PushFailedError : 429/5xx Exhausted -> Error Trigger

    PushedSafeOnly --> RolledBack : POST /webhook/p07/rollback
    PushedAll --> RolledBack : POST /webhook/p07/rollback
    RolledBack --> [*] : Exact NUMERIC(12,2) Pre-Update Catalog Restored
```

---

## 3. $0/Month Bill of Materials (100% Open-Source Stack)

| Component | Pinned Image / Endpoint | Role in Project 07 | Monthly Cost |
| :--- | :--- | :--- | :--- |
| **n8n Community Edition** | `docker.n8n.io/n8nio/n8n:2.49.6` | Orchestrates Parent + 3 nested Sub-Workflows + native HITL Form | **$0** |
| **PostgreSQL** | `postgres:16.8-alpine` | Isolated schema `proj07_woo` (`NUMERIC(12,2)` exact pricing ledger) | **$0** |
| **MinIO S3** | `coollabsio/minio:RELEASE.2025-10-15T17-29-55Z` | Archives staged diff CSVs & pre-update rollback snapshots (`woo-snapshots`) | **$0** |
| **Doc-Parser (`pdfplumber`)** | `n8n-shared-doc-parser:1.0.0` (`python:3.12.9-slim-bookworm`) | Deterministic table & text extraction from PDF supplier price lists | **$0** |
| **Frankfurter / ECB FX API** | `https://api.frankfurter.app/latest` | Live European Central Bank exchange rates (free, no API key) | **$0** |
| **Mock WooCommerce REST v3** | `n8n-proj07-mock-woo:1.0.0` (`python:3.12.9-slim-bookworm`) | Exact `/wp-json/wc/v3/products` & `/batch` sidecar (`:8107`) with 429 toggle | **$0** |
| **Mailpit + GreenMail IMAP** | `axllent/mailpit:v1.33.1` + `greenmail/standalone:2.1.15` | Local SMTP/IMAP mailbox (`suppliers@local.test`) for emailed feeds | **$0** |
| **Mock Notification Sink** | `n8n-shared-mock-sink:1.0.0` | Captures HITL approval cards, sanity aborts, and rollback alerts (`/webhook/p07`) | **$0** |
| **LLM / Paid APIs** | *Strictly Omitted* | 100% deterministic pricing, FX, margin, and diff math | **$0** |

---

## 4. Repository Layout

```text
n8n-07-woo-supplier-price-margin-guard/
├── workflows/
│   ├── 00_parent_woo_supplier_feed_orchestrator.json
│   ├── 01_sub_feed_ingest_sanity_gate.json
│   ├── 02_sub_margin_diff_hitl_staging.json
│   └── 03_sub_transactional_woo_batch_pusher.json
├── sql/
│   ├── schema.sql                  # Idempotent DDL for proj07_woo (100% NUMERIC(12,2) money)
│   └── seed_test_data.sql          # Seeds EURO_PARTS_DE, ALPINE_PDF_EU & 5-SKU cost baseline
├── mock-woo/
│   └── Dockerfile                  # Pinned python:3.12.9-slim-bookworm
├── tests/
│   ├── mock_woo_api.py             # Stdlib WooCommerce REST v3 emulator with 429 chaos toggle
│   ├── generate_fixture_pdf.py     # Stdlib / Gotenberg supplier PDF price-list generator
│   ├── fixtures/
│   │   ├── valid_eur_feed.csv
│   │   ├── corrupted_missing_rows.csv
│   │   ├── margin_spike_feed.csv
│   │   └── valid_supplier_pricelist.pdf
│   ├── run_tests.py                # 100% stdlib E2E test suite (S1–S7)
│   └── TEST_REPORT.md              # Auto-generated live execution & DB proof report
├── docker-compose.yml              # Boots proj07-mock-woo on port 8107 (n8n_shared_infra)
├── .env.example
└── .gitignore
```

---

## 5. 5-Minute Localhost Quickstart

```bash
# 1. Start the pinned Mock WooCommerce REST v3 sidecar (port 8107)
docker compose up -d --build

# 2. Initialize isolated Postgres schema `proj07_woo` & seed test suppliers
docker exec -i shared-postgres psql -U n8n_admin -d n8n_portfolio < sql/schema.sql
docker exec -i shared-postgres psql -U n8n_admin -d n8n_portfolio < sql/seed_test_data.sql

# 3. Import & publish workflows in deploy order (03 -> 01 -> 02 -> 00) in local n8n (http://localhost:5678)
#    All 4 exported JSONs in workflows/ are pre-wired with credentials & node versions.

# 4. Run the full live end-to-end verification suite (generates tests/TEST_REPORT.md)
python tests/run_tests.py
```

---

## 6. Verified End-to-End Test Matrix

Full live HTTP status codes, real n8n execution IDs, live Frankfurter FX rates, MinIO snapshot keys, and PostgreSQL state transitions are captured automatically in [**`tests/TEST_REPORT.md`**](tests/TEST_REPORT.md):

| ID | Test Scenario | Guardrail Verified |
| :--- | :--- | :--- |
| **S1** | Valid EUR supplier CSV -> Live Frankfurter FX -> HITL `Approve Safe Updates Only` | Live ECB FX conversion, MinIO diff CSV & pre-update snapshot, WooCommerce mutates ONLY `regular_price` & `stock_quantity` while preserving `description`, `images`, and `sale_price` |
| **S2** | Corrupted CSV (`>20%` missing rows: 2 vs 5 baseline) | `ROW_COUNT_DROP_ABORT` (HTTP 422), **0** WooCommerce writes, Postgres abort row, alert sent to `/webhook/p07` |
| **S3** | `>15%` cost spike & negative/below-floor margin breach (`margin_spike_feed.csv`) | `Approve Safe Updates Only` pushes 3 safe SKUs and strictly isolates/skips the 2 breach SKUs (`skipped_unsafe`, untouched in WooCommerce) |
| **S4** | Valid PDF price list (`valid_supplier_pricelist.pdf`) | Parsed deterministically via `doc-parser:8001` (`pdfplumber`), FX normalized, staged in Postgres & MinIO |
| **S5** | 1-Click Rollback (`POST /webhook/p07/rollback`) | Downloads exact pre-update JSON from MinIO `woo-snapshots` and restores exact `NUMERIC(12,2)` WooCommerce prices & stock |
| **S6** | WooCommerce HTTP `429` Rate-Limit Backoff + HTTP `400` Validation | Absorbs 2 consecutive simulated `429` responses via exponential retry and succeeds on attempt 3; malformed ingest rejected with HTTP `400` |
| **S7** | PostgreSQL `proj07_woo` Monetary Precision Audit | Confirms 100% `NUMERIC(12,2)` / `NUMERIC(12,6)` numeric columns with zero `REAL`/`DOUBLE PRECISION` floats |

---

## 7. Security & Future-Proofing Checklist

- [x] **Zero Hardcoded Secrets:** All URLs and credentials reference `$env.*` variables and n8n encrypted credentials (`cred_shared_postgres_01`, `cred_shared_minio_s3_01`, `cred_shared_imap_woo`).
- [x] **Strict Field Allow-List on Catalog Writes:** WooCommerce batch payloads only ever emit `{ id, regular_price, stock_quantity }` — product `description`, `images`, `sale_price`, and `delete` operations are structurally impossible.
- [x] **Exact Decimal Accounting:** Every monetary column in `proj07_woo` is `NUMERIC(12,2)` (zero IEEE-754 float columns).
- [x] **Parameterized SQL Only:** Every PostgreSQL query uses positional `$1, $2...` parameters via `queryReplacement` (zero string interpolation).
- [x] **Pinned Container Tags:** `python:3.12.9-slim-bookworm` and pinned shared-infra image digests — zero `:latest` tags anywhere.
- [x] **Dedicated Error Trigger & Retry Backoff:** All external HTTP/S3 calls use `retryOnFail` with backoff, and Sub-WF 3 owns the workflow-level `Error Trigger` attached across Sub-WF 1, Sub-WF 2, and Parent.
