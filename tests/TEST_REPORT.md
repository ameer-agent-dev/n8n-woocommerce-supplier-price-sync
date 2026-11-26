# Test Report — Project 07 (`n8n-07-woo-supplier-price-margin-guard`)

**Executed At:** `2026-11-26T16:32:30.245030+00:00`  
**Result:** `7/7` scenarios **PASSED**  
**n8n Instance:** `http://localhost:5678` (self-hosted n8n CE)  
**Mock WooCommerce Sidecar:** `http://localhost:8107` (`proj07-mock-woo` REST v3)  
**PostgreSQL Schema:** `proj07_woo` (`n8n_portfolio`)  
**MinIO Bucket:** `woo-snapshots`  

## End-to-End Scenario Matrix

| ID | Scenario | Status | HTTP / Check | Real n8n Execution IDs | Verification Proof |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **S1** | Valid EUR CSV + Live Frankfurter FX + HITL Safe Approval + MinIO Snapshot | **PASS** | `ingest=200, approve=200` | `parent=1654, ingest=1655, stage=1656, approve=1657, push=1658` | Live Frankfurter EUR->USD=1.097500 (2026-11-26); 5/5 SKUs staged & pushed; MinIO diff=`diffs/BATCH-S1-20261126163207_diff.csv`, snapshot=`snapshots/SNAP-BATCH-S1-20261126163207.json`; SKU-WIDGET-001 price `34.99` -> `36.50` (stock `120` -> `135`); protected description/images/sale_price 100% preserved. |
| **S2** | Corrupted CSV (>20% Missing Rows) Sanity-Gate Circuit-Breaker | **PASS** | `ingest=422` | `parent=1659, ingest=1660` | 2 incoming rows vs 5 prior rows (`60.00%` drop > 20% limit) -> `ROW_COUNT_DROP_ABORT` (HTTP 422); WooCommerce `batch_write_count` unchanged (`1` -> `1`, 0 writes); abort recorded in Postgres and alerted to `/webhook/p07`. |
| **S3** | >15% Cost Spike & Margin-Floor Breach Isolation (Approve Safe Only) | **PASS** | `ingest=200, approve=200` | `parent=1662, stage=1664, approve=1665, push=1666` | 3 SAFE SKUs (`SKU-WIDGET-001`, `SKU-VALVE-002`, `SKU-GASKET-003`) pushed; 2 breach SKUs (`SKU-PUMP-004`=SPIKE_AND_MARGIN_BREACH, `SKU-SENSOR-005`=SPIKE_AND_MARGIN_BREACH) isolated as `skipped_unsafe` with Woo prices untouched (`$159.00` & `$68.00`). |
| **S4** | Valid PDF Supplier Price Sheet via doc-parser (pdfplumber) + FX Staging | **PASS** | `ingest=200` | `parent=1667, ingest=1668, stage=1669` | Parsed `valid_supplier_pricelist.pdf` via `pdfplumber` (5/5 SKUs extracted); FX EUR->USD=`1.0975`; staged 5 safe diffs in Postgres and MinIO `diffs/BATCH-S4-PDF-20261126163207_diff.csv`. |
| **S5** | 1-Click Rollback from MinIO Snapshot Restores Exact Pre-Update Prices | **PASS** | `rollback=200` | `rollback=1661` | Downloaded `snapshots/SNAP-BATCH-S1-20261126163207.json` from MinIO `woo-snapshots`; restored 5/5 SKUs to exact pre-S1 NUMERIC(12,2) prices (`34.99, 89.50, 19.25, 159.00, 68.00`) and stock (`120, 45, 300, 18, 64`); DB status=`rolled_back`. |
| **S6** | WooCommerce HTTP 429 Backoff Auto-Recovery + HTTP 400 Input Validation | **PASS** | `approve_after_429=200, empty_ingest=400` | `approve=1670, push=1671` | Simulated 2 consecutive HTTP 429 rate-limit responses (`chaos_triggered_count` +2); Sub-WF 3 retried automatically and pushed 5/5 PDF SKUs cleanly (`snapshot_id=SNAP-BATCH-S4-PDF-20261126163207`); empty `/webhook/p07/ingest` rejected with HTTP 400 `validation_error`. |
| **S7** | PostgreSQL proj07_woo Exact NUMERIC(12,2) Schema Audit | **PASS** | `psql=OK` | `schema-audit` | Verified 20 exact `NUMERIC` columns across all 4 tables in `proj07_woo` with **0** `REAL`/`DOUBLE PRECISION` float columns. |

## Live n8n Execution Log (`n8n_app.execution_entity`)

| Execution ID | Workflow ID | Workflow Name | Status | Mode | Started At |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `1672` | `bR9TL7YQSy3hU91t` | Orchestrate WooCommerce Supplier Price Guard | `success` | `webhook` | `2026-11-26T16:32:27.478+00:00` |
| `1671` | `l3PNvQJpHlbKpkf7` | Push WooCommerce Batches and Handle Rollback | `success` | `integrated` | `2026-11-26T16:32:24.054+00:00` |
| `1670` | `uH5B3Z6uZpHoO4gK` | Stage Margin Diffs and Handle HITL Approval | `success` | `webhook` | `2026-11-26T16:32:23.925+00:00` |
| `1669` | `uH5B3Z6uZpHoO4gK` | Stage Margin Diffs and Handle HITL Approval | `success` | `integrated` | `2026-11-26T16:32:22.667+00:00` |
| `1668` | `HKuDA3KDsYTEz2CT` | Ingest Supplier Feed and Enforce Sanity Gate | `success` | `integrated` | `2026-11-26T16:32:21.832+00:00` |
| `1667` | `bR9TL7YQSy3hU91t` | Orchestrate WooCommerce Supplier Price Guard | `success` | `webhook` | `2026-11-26T16:32:21.678+00:00` |
| `1666` | `l3PNvQJpHlbKpkf7` | Push WooCommerce Batches and Handle Rollback | `success` | `integrated` | `2026-11-26T16:32:20.484+00:00` |
| `1665` | `uH5B3Z6uZpHoO4gK` | Stage Margin Diffs and Handle HITL Approval | `success` | `webhook` | `2026-11-26T16:32:20.287+00:00` |
| `1664` | `uH5B3Z6uZpHoO4gK` | Stage Margin Diffs and Handle HITL Approval | `success` | `integrated` | `2026-11-26T16:32:20.004+00:00` |
| `1663` | `HKuDA3KDsYTEz2CT` | Ingest Supplier Feed and Enforce Sanity Gate | `success` | `integrated` | `2026-11-26T16:32:19.678+00:00` |
| `1662` | `bR9TL7YQSy3hU91t` | Orchestrate WooCommerce Supplier Price Guard | `success` | `webhook` | `2026-11-26T16:32:19.624+00:00` |
| `1661` | `l3PNvQJpHlbKpkf7` | Push WooCommerce Batches and Handle Rollback | `success` | `webhook` | `2026-11-26T16:32:17.549+00:00` |
| `1660` | `HKuDA3KDsYTEz2CT` | Ingest Supplier Feed and Enforce Sanity Gate | `success` | `integrated` | `2026-11-26T16:32:16.216+00:00` |
| `1659` | `bR9TL7YQSy3hU91t` | Orchestrate WooCommerce Supplier Price Guard | `success` | `webhook` | `2026-11-26T16:32:16.107+00:00` |
| `1658` | `l3PNvQJpHlbKpkf7` | Push WooCommerce Batches and Handle Rollback | `success` | `integrated` | `2026-11-26T16:32:13.924+00:00` |
| `1657` | `uH5B3Z6uZpHoO4gK` | Stage Margin Diffs and Handle HITL Approval | `success` | `webhook` | `2026-11-26T16:32:13.556+00:00` |
| `1656` | `uH5B3Z6uZpHoO4gK` | Stage Margin Diffs and Handle HITL Approval | `success` | `integrated` | `2026-11-26T16:32:12.22+00:00` |
| `1655` | `HKuDA3KDsYTEz2CT` | Ingest Supplier Feed and Enforce Sanity Gate | `success` | `integrated` | `2026-11-26T16:32:10.61+00:00` |
| `1654` | `bR9TL7YQSy3hU91t` | Orchestrate WooCommerce Supplier Price Guard | `success` | `webhook` | `2026-11-26T16:32:10.209+00:00` |
