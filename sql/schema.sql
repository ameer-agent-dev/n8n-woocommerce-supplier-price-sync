-- Project 07: Multi-Supplier WooCommerce CSV/PDF Price-List & Stock-Feed Diffing
-- Schema: proj07_woo
-- Strictly idempotent DDL; ALL monetary/price/cost/margin columns use NUMERIC(12,2).

CREATE SCHEMA IF NOT EXISTS proj07_woo;

-- 1. Supplier column maps, FX currency, and guardrail circuit-breaker thresholds
CREATE TABLE IF NOT EXISTS proj07_woo.supplier_mappings (
    id                  BIGSERIAL PRIMARY KEY,
    supplier_code       TEXT NOT NULL UNIQUE,
    supplier_name       TEXT NOT NULL,
    sender_domain       TEXT NOT NULL,
    base_currency       TEXT NOT NULL DEFAULT 'EUR',
    feed_format         TEXT NOT NULL DEFAULT 'CSV',
    column_map          JSONB NOT NULL DEFAULT '{}'::jsonb,
    duty_shipping_pct   NUMERIC(12,2) NOT NULL DEFAULT 0.00,
    target_markup_pct   NUMERIC(12,2) NOT NULL DEFAULT 90.00,
    min_margin_pct      NUMERIC(12,2) NOT NULL DEFAULT 25.00,
    max_cost_spike_pct  NUMERIC(12,2) NOT NULL DEFAULT 15.00,
    max_row_drop_pct    NUMERIC(12,2) NOT NULL DEFAULT 20.00,
    max_null_price_pct  NUMERIC(12,2) NOT NULL DEFAULT 5.00,
    prior_row_count     INTEGER NOT NULL DEFAULT 5,
    active              BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_proj07_supplier_domain
    ON proj07_woo.supplier_mappings (LOWER(sender_domain));

-- 2. Historical landed SKU costs & WooCommerce prices (exact NUMERIC(12,2))
CREATE TABLE IF NOT EXISTS proj07_woo.sku_cost_history (
    id                      BIGSERIAL PRIMARY KEY,
    supplier_code           TEXT NOT NULL REFERENCES proj07_woo.supplier_mappings(supplier_code) ON DELETE CASCADE,
    sku                     TEXT NOT NULL,
    raw_cost                NUMERIC(12,2) NOT NULL,
    source_currency         TEXT NOT NULL DEFAULT 'EUR',
    fx_rate                 NUMERIC(12,6) NOT NULL DEFAULT 1.000000,
    landed_cost_usd         NUMERIC(12,2) NOT NULL,
    woo_regular_price_usd   NUMERIC(12,2) NOT NULL,
    stock_quantity          INTEGER NOT NULL DEFAULT 0,
    batch_id                TEXT NOT NULL,
    recorded_at             TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_proj07_sku_cost_batch UNIQUE (supplier_code, sku, batch_id)
);

CREATE INDEX IF NOT EXISTS idx_proj07_cost_history_lookup
    ON proj07_woo.sku_cost_history (supplier_code, sku, recorded_at DESC);

-- 3. Staged price/stock diffs awaiting or completed after HITL review
CREATE TABLE IF NOT EXISTS proj07_woo.staged_price_diffs (
    id                          BIGSERIAL PRIMARY KEY,
    batch_id                    TEXT NOT NULL,
    supplier_code               TEXT NOT NULL,
    woo_product_id              INTEGER NOT NULL,
    sku                         TEXT NOT NULL,
    product_name                TEXT NOT NULL DEFAULT '',
    source_currency             TEXT NOT NULL DEFAULT 'EUR',
    raw_cost                    NUMERIC(12,2) NOT NULL,
    fx_rate                     NUMERIC(12,6) NOT NULL DEFAULT 1.000000,
    prior_landed_cost_usd       NUMERIC(12,2) NOT NULL,
    new_landed_cost_usd         NUMERIC(12,2) NOT NULL,
    cost_change_pct             NUMERIC(12,2) NOT NULL DEFAULT 0.00,
    current_woo_price           NUMERIC(12,2) NOT NULL,
    proposed_woo_price          NUMERIC(12,2) NOT NULL,
    current_stock               INTEGER NOT NULL DEFAULT 0,
    proposed_stock              INTEGER NOT NULL DEFAULT 0,
    margin_at_current_price_pct NUMERIC(12,2) NOT NULL DEFAULT 0.00,
    proposed_margin_pct         NUMERIC(12,2) NOT NULL DEFAULT 0.00,
    risk_status                 TEXT NOT NULL,
    risk_reason                 TEXT NOT NULL DEFAULT '',
    approval_status             TEXT NOT NULL DEFAULT 'pending_hitl',
    minio_diff_csv_key          TEXT NOT NULL DEFAULT '',
    created_at                  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at                  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_proj07_staged_batch_sku UNIQUE (batch_id, sku)
);

CREATE INDEX IF NOT EXISTS idx_proj07_staged_batch
    ON proj07_woo.staged_price_diffs (batch_id, risk_status);

-- 4. Import batch audit log & MinIO pre-update rollback snapshot registry
CREATE TABLE IF NOT EXISTS proj07_woo.import_snapshots (
    id                  BIGSERIAL PRIMARY KEY,
    snapshot_id         TEXT NOT NULL UNIQUE,
    batch_id            TEXT NOT NULL,
    supplier_code       TEXT NOT NULL,
    source_filename     TEXT NOT NULL DEFAULT '',
    feed_format         TEXT NOT NULL DEFAULT 'CSV',
    status              TEXT NOT NULL,
    fx_currency         TEXT NOT NULL DEFAULT 'EUR',
    fx_rate             NUMERIC(12,6) NOT NULL DEFAULT 1.000000,
    fx_date             TEXT NOT NULL DEFAULT '',
    incoming_row_count  INTEGER NOT NULL DEFAULT 0,
    prior_row_count     INTEGER NOT NULL DEFAULT 0,
    safe_sku_count      INTEGER NOT NULL DEFAULT 0,
    flagged_sku_count   INTEGER NOT NULL DEFAULT 0,
    pushed_sku_count    INTEGER NOT NULL DEFAULT 0,
    skipped_sku_count   INTEGER NOT NULL DEFAULT 0,
    minio_bucket        TEXT NOT NULL DEFAULT 'woo-snapshots',
    minio_diff_csv_key  TEXT NOT NULL DEFAULT '',
    minio_snapshot_key  TEXT NOT NULL DEFAULT '',
    decision            TEXT NOT NULL DEFAULT '',
    decided_by          TEXT NOT NULL DEFAULT '',
    error_details       TEXT NOT NULL DEFAULT '',
    metadata            JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    pushed_at           TIMESTAMPTZ,
    rolled_back_at      TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_proj07_snapshots_batch
    ON proj07_woo.import_snapshots (batch_id);
