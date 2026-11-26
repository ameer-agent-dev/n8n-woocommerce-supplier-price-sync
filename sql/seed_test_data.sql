-- Project 07: Idempotent Test Seed Data for proj07_woo
-- Seeds 2 whitelisted European suppliers (CSV & PDF) + initial 5-SKU baseline cost history.

INSERT INTO proj07_woo.supplier_mappings (
    supplier_code,
    supplier_name,
    sender_domain,
    base_currency,
    feed_format,
    column_map,
    duty_shipping_pct,
    target_markup_pct,
    min_margin_pct,
    max_cost_spike_pct,
    max_row_drop_pct,
    max_null_price_pct,
    prior_row_count,
    active
)
VALUES
(
    'EURO_PARTS_DE',
    'EuroParts GmbH Wholesale',
    'europarts.local.test',
    'EUR',
    'CSV',
    '{"sku":"article_sku","cost":"wholesale_eur","stock":"qty_avail","name":"item_title"}'::jsonb,
    0.00,
    90.00,
    25.00,
    15.00,
    20.00,
    5.00,
    5,
    TRUE
),
(
    'ALPINE_PDF_EU',
    'Alpine Industrial Price-List EU',
    'alpinepdf.local.test',
    'EUR',
    'PDF',
    '{"sku":"SKU","cost":"UNIT_EUR","stock":"STOCK","name":"PRODUCT"}'::jsonb,
    0.00,
    90.00,
    25.00,
    15.00,
    20.00,
    5.00,
    5,
    TRUE
)
ON CONFLICT (supplier_code) DO UPDATE SET
    supplier_name      = EXCLUDED.supplier_name,
    sender_domain      = EXCLUDED.sender_domain,
    base_currency      = EXCLUDED.base_currency,
    feed_format        = EXCLUDED.feed_format,
    column_map         = EXCLUDED.column_map,
    duty_shipping_pct  = EXCLUDED.duty_shipping_pct,
    target_markup_pct  = EXCLUDED.target_markup_pct,
    min_margin_pct     = EXCLUDED.min_margin_pct,
    max_cost_spike_pct = EXCLUDED.max_cost_spike_pct,
    max_row_drop_pct   = EXCLUDED.max_row_drop_pct,
    max_null_price_pct = EXCLUDED.max_null_price_pct,
    prior_row_count    = EXCLUDED.prior_row_count,
    active             = EXCLUDED.active,
    updated_at         = NOW();

-- Baseline prior landed costs (USD, NUMERIC(12,2)) for all 5 catalog SKUs across both suppliers
INSERT INTO proj07_woo.sku_cost_history (
    supplier_code,
    sku,
    raw_cost,
    source_currency,
    fx_rate,
    landed_cost_usd,
    woo_regular_price_usd,
    stock_quantity,
    batch_id
)
VALUES
    ('EURO_PARTS_DE', 'SKU-WIDGET-001', 18.00, 'EUR', 1.083333, 19.50, 34.99, 120, 'SEED-BASELINE-2026'),
    ('EURO_PARTS_DE', 'SKU-VALVE-002',  44.75, 'EUR', 1.083799, 48.50, 89.50,  45, 'SEED-BASELINE-2026'),
    ('EURO_PARTS_DE', 'SKU-GASKET-003',  9.05, 'EUR', 1.082873,  9.80, 19.25, 300, 'SEED-BASELINE-2026'),
    ('EURO_PARTS_DE', 'SKU-PUMP-004',   79.80, 'EUR', 1.083960, 86.50, 159.00, 18, 'SEED-BASELINE-2026'),
    ('EURO_PARTS_DE', 'SKU-SENSOR-005', 34.15, 'EUR', 1.083455, 37.00, 68.00,  64, 'SEED-BASELINE-2026'),
    ('ALPINE_PDF_EU', 'SKU-WIDGET-001', 18.00, 'EUR', 1.083333, 19.50, 34.99, 120, 'SEED-BASELINE-2026'),
    ('ALPINE_PDF_EU', 'SKU-VALVE-002',  44.75, 'EUR', 1.083799, 48.50, 89.50,  45, 'SEED-BASELINE-2026'),
    ('ALPINE_PDF_EU', 'SKU-GASKET-003',  9.05, 'EUR', 1.082873,  9.80, 19.25, 300, 'SEED-BASELINE-2026'),
    ('ALPINE_PDF_EU', 'SKU-PUMP-004',   79.80, 'EUR', 1.083960, 86.50, 159.00, 18, 'SEED-BASELINE-2026'),
    ('ALPINE_PDF_EU', 'SKU-SENSOR-005', 34.15, 'EUR', 1.083455, 37.00, 68.00,  64, 'SEED-BASELINE-2026')
ON CONFLICT (supplier_code, sku, batch_id) DO UPDATE SET
    raw_cost              = EXCLUDED.raw_cost,
    fx_rate               = EXCLUDED.fx_rate,
    landed_cost_usd       = EXCLUDED.landed_cost_usd,
    woo_regular_price_usd = EXCLUDED.woo_regular_price_usd,
    stock_quantity        = EXCLUDED.stock_quantity,
    recorded_at           = NOW();
