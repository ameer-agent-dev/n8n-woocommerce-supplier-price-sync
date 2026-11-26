#!/usr/bin/env python3
"""
Generate a valid, searchable PDF supplier price list (`valid_supplier_pricelist.pdf`)
that `pdfplumber` (`shared-doc-parser:8001`) extracts cleanly as both tables and text.

100% Python standard library — supports:
  1. Pure-stdlib PDF 1.4 writer with vector grid lines + Helvetica text (works completely offline/sandboxed).
  2. Optional Gotenberg Chromium HTML-to-PDF upgrade when `http://localhost:3000` is reachable.
"""

from __future__ import annotations

import os
import pathlib
import urllib.error
import urllib.request
import uuid

FIXTURES_DIR = pathlib.Path(__file__).resolve().parent / "fixtures"
GOTENBERG_URL = os.environ.get("GOTENBERG_URL", "http://localhost:3000").rstrip("/")

PRICE_ROWS: list[tuple[str, str, str, str]] = [
    ("SKU-WIDGET-001", "Industrial Brass Widget", "17.40", "130"),
    ("SKU-VALVE-002", "High-Pressure Check Valve", "43.20", "50"),
    ("SKU-GASKET-003", "Silicone Seal Gasket Pack", "8.55", "315"),
    ("SKU-PUMP-004", "Compact Diaphragm Pump", "77.00", "22"),
    ("SKU-SENSOR-005", "Digital Flow Sensor", "32.80", "70"),
]


def _escape_pdf_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_stdlib_pdf() -> bytes:
    """Build a valid single-page PDF 1.4 with vector grid lines + tabular SKU/EUR/Stock rows."""
    ops: list[str] = []

    # Title block
    ops.append("BT /F1 15 Tf 40 760 Td (ALPINE INDUSTRIAL EU - SUPPLIER PRICE LIST \\(EUR\\)) Tj ET")
    ops.append("BT /F1 10 Tf 40 742 Td (Supplier Code: ALPINE_PDF_EU | Currency: EUR | Effective Date: 2026-11-26) Tj ET")

    # Table grid coordinates (4 columns: SKU, Product, Unit Cost EUR, Stock Qty)
    col_x = [40, 170, 385, 480, 565]
    top_y = 715
    row_h = 26
    all_rows = [("SKU", "PRODUCT", "UNIT_EUR", "STOCK")] + PRICE_ROWS
    bottom_y = top_y - row_h * len(all_rows)

    ops.append("0.75 w 0 0 0 RG")
    # Horizontal lines
    for r in range(len(all_rows) + 1):
        y = top_y - r * row_h
        ops.append(f"{col_x[0]} {y} m {col_x[-1]} {y} l S")
    # Vertical lines
    for x in col_x:
        ops.append(f"{x} {top_y} m {x} {bottom_y} l S")

    # Cell text
    for r_idx, row in enumerate(all_rows):
        y_text = top_y - (r_idx + 1) * row_h + 8
        font_size = 10 if r_idx == 0 else 9
        for c_idx, cell in enumerate(row):
            x_text = col_x[c_idx] + 6
            ops.append(f"BT /F1 {font_size} Tf {x_text} {y_text} Td ({_escape_pdf_text(cell)}) Tj ET")

    ops.append("BT /F1 8 Tf 40 500 Td (Deterministic PDF fixture for n8n Project 07 pdfplumber ingestion.) Tj ET")

    stream_data = ("\n".join(ops) + "\n").encode("latin-1")

    objects: list[bytes] = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n",
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        (
            f"5 0 obj << /Length {len(stream_data)} >>\nstream\n".encode("latin-1")
            + stream_data
            + b"endstream\nendobj\n"
        ),
    ]

    buf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for obj in objects:
        offsets.append(len(buf))
        buf.extend(obj)

    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(offsets)}\n".encode("latin-1"))
    buf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))

    buf.extend(
        (
            f"trailer << /Size {len(offsets)} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("latin-1")
    )
    return bytes(buf)


def build_gotenberg_pdf() -> bytes:
    """Render an HTML table to PDF via Gotenberg Chromium when available."""
    rows_html = "\n".join(
        f"<tr><td>{sku}</td><td>{name}</td><td>{price}</td><td>{stock}</td></tr>"
        for sku, name, price, stock in PRICE_ROWS
    )
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<style>
  body {{ font-family: Arial, Helvetica, sans-serif; color: #0f172a; margin: 36px; }}
  h1 {{ font-size: 20px; border-bottom: 2px solid #0f172a; padding-bottom: 8px; }}
  p {{ font-size: 12px; color: #334155; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 16px; }}
  th, td {{ border: 1px solid #0f172a; padding: 8px 10px; text-align: left; font-size: 12px; }}
  th {{ background: #e2e8f0; }}
</style>
</head>
<body>
  <h1>ALPINE INDUSTRIAL EU - SUPPLIER PRICE LIST (EUR)</h1>
  <p>Supplier Code: ALPINE_PDF_EU | Currency: EUR | Effective Date: 2026-11-26</p>
  <table>
    <thead>
      <tr><th>SKU</th><th>PRODUCT</th><th>UNIT_EUR</th><th>STOCK</th></tr>
    </thead>
    <tbody>
      {rows_html}
    </tbody>
  </table>
</body>
</html>
"""
    boundary = f"----P07GotenbergBoundary{uuid.uuid4().hex}"
    body = b"".join(
        [
            f"--{boundary}\r\n".encode("utf-8"),
            b'Content-Disposition: form-data; name="files"; filename="index.html"\r\n',
            b"Content-Type: text/html; charset=utf-8\r\n\r\n",
            html.encode("utf-8"),
            b"\r\n",
            f"--{boundary}--\r\n".encode("utf-8"),
        ]
    )
    req = urllib.request.Request(
        f"{GOTENBERG_URL}/forms/chromium/convert/html",
        data=body,
        method="POST",
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Content-Length": str(len(body)),
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        pdf_bytes = resp.read()
    if not pdf_bytes.startswith(b"%PDF-"):
        raise RuntimeError("Gotenberg did not return valid PDF bytes")
    return pdf_bytes


def generate_pdf(prefer_gotenberg: bool = True, output_dir: pathlib.Path = FIXTURES_DIR) -> pathlib.Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    out_path = output_dir / "valid_supplier_pricelist.pdf"
    pdf_bytes: bytes | None = None
    if prefer_gotenberg:
        try:
            pdf_bytes = build_gotenberg_pdf()
        except (urllib.error.URLError, TimeoutError, OSError, RuntimeError):
            pdf_bytes = None
    if pdf_bytes is None:
        pdf_bytes = build_stdlib_pdf()
    out_path.write_bytes(pdf_bytes)
    return out_path


if __name__ == "__main__":
    path = generate_pdf(prefer_gotenberg=False)
    print(f"[OK] Generated {path} ({path.stat().st_size:,} bytes)")
