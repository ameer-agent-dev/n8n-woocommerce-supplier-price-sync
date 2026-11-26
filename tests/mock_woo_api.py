#!/usr/bin/env python3
"""
Project 07 Sidecar: Exact WooCommerce REST v3 Products & Batch API Emulator.

100% Python standard library (zero pip dependencies) so it runs identically inside
python:3.12.9-slim-bookworm (container `proj07-mock-woo`, port 8107) or locally.

Endpoints:
  GET  /health
  GET  /wp-json/wc/v3/products[?sku=...]
  GET  /wp-json/wc/v3/products/<id>
  PUT  /wp-json/wc/v3/products/<id>
  POST /wp-json/wc/v3/products/batch
  POST /admin/reset
  POST /admin/mode   (toggle 429/503 rate-limit/chaos behavior + inspect stats)
  GET  /admin/stats
"""

from __future__ import annotations

import copy
import datetime as dt
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import threading
from typing import Any
from urllib.parse import parse_qs, urlparse

HOST = os.environ.get("MOCK_WOO_HOST", "0.0.0.0")
PORT = int(os.environ.get("MOCK_WOO_PORT", "8107"))

SEED_PRODUCTS: list[dict[str, Any]] = [
    {
        "id": 101,
        "sku": "SKU-WIDGET-001",
        "name": "Industrial Brass Widget",
        "regular_price": "34.99",
        "sale_price": "",
        "stock_quantity": 120,
        "manage_stock": True,
        "status": "publish",
        "description": "Protected Industrial Brass Widget description - never overwritten by price guard.",
        "images": [{"id": 1, "src": "https://cdn.local.test/assets/widget-001.png"}],
    },
    {
        "id": 102,
        "sku": "SKU-VALVE-002",
        "name": "High-Pressure Check Valve",
        "regular_price": "89.50",
        "sale_price": "82.00",
        "stock_quantity": 45,
        "manage_stock": True,
        "status": "publish",
        "description": "Protected High-Pressure Check Valve description - never overwritten by price guard.",
        "images": [{"id": 2, "src": "https://cdn.local.test/assets/valve-002.png"}],
    },
    {
        "id": 103,
        "sku": "SKU-GASKET-003",
        "name": "Silicone Seal Gasket Pack",
        "regular_price": "19.25",
        "sale_price": "",
        "stock_quantity": 300,
        "manage_stock": True,
        "status": "publish",
        "description": "Protected Silicone Seal Gasket Pack description - never overwritten by price guard.",
        "images": [{"id": 3, "src": "https://cdn.local.test/assets/gasket-003.png"}],
    },
    {
        "id": 104,
        "sku": "SKU-PUMP-004",
        "name": "Compact Diaphragm Pump",
        "regular_price": "159.00",
        "sale_price": "149.00",
        "stock_quantity": 18,
        "manage_stock": True,
        "status": "publish",
        "description": "Protected Compact Diaphragm Pump description - never overwritten by price guard.",
        "images": [{"id": 4, "src": "https://cdn.local.test/assets/pump-004.png"}],
    },
    {
        "id": 105,
        "sku": "SKU-SENSOR-005",
        "name": "Digital Flow Sensor",
        "regular_price": "68.00",
        "sale_price": "",
        "stock_quantity": 64,
        "manage_stock": True,
        "status": "publish",
        "description": "Protected Digital Flow Sensor description - never overwritten by price guard.",
        "images": [{"id": 5, "src": "https://cdn.local.test/assets/sensor-005.png"}],
    },
]

STATE_LOCK = threading.Lock()
PRODUCTS: dict[int, dict[str, Any]] = {}
CHAOS_MODE: dict[str, Any] = {
    "status_code": 0,
    "retry_after": 1,
    "remaining_failures": 0,
    "apply_to": "batch",
}
STATS: dict[str, Any] = {
    "get_count": 0,
    "batch_write_count": 0,
    "single_write_count": 0,
    "updated_skus_total": 0,
    "chaos_triggered_count": 0,
    "last_batch_at": None,
    "mutation_log": [],
}


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def _fmt_price(val: Any) -> str:
    try:
        dec = Decimal(str(val).strip()).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if dec < Decimal("0.00"):
            raise ValueError("negative price")
        return f"{dec:.2f}"
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid regular_price value: {val!r}") from exc


def reset_state() -> dict[str, Any]:
    with STATE_LOCK:
        PRODUCTS.clear()
        for prod in SEED_PRODUCTS:
            PRODUCTS[prod["id"]] = copy.deepcopy(prod)
        CHAOS_MODE.update(
            {
                "status_code": 0,
                "retry_after": 1,
                "remaining_failures": 0,
                "apply_to": "batch",
            }
        )
        STATS.update(
            {
                "get_count": 0,
                "batch_write_count": 0,
                "single_write_count": 0,
                "updated_skus_total": 0,
                "chaos_triggered_count": 0,
                "last_batch_at": None,
                "mutation_log": [],
            }
        )
        return {"ok": True, "products_reset": len(PRODUCTS), "timestamp": _now_iso()}


def _check_chaos(op: str) -> tuple[int, dict[str, str], dict[str, Any]] | None:
    code = int(CHAOS_MODE.get("status_code", 0))
    rem = int(CHAOS_MODE.get("remaining_failures", 0))
    apply_to = str(CHAOS_MODE.get("apply_to", "batch")).lower()
    if code > 0 and rem > 0 and (apply_to == "all" or apply_to == op):
        CHAOS_MODE["remaining_failures"] = rem - 1
        STATS["chaos_triggered_count"] += 1
        headers: dict[str, str] = {}
        if code == 429:
            headers["Retry-After"] = str(int(CHAOS_MODE.get("retry_after", 1)))
        body = {
            "code": f"woo_mock_http_{code}",
            "message": f"Simulated WooCommerce REST v3 HTTP {code} ({op})",
            "remaining_failures_after": CHAOS_MODE["remaining_failures"],
        }
        return code, headers, body
    return None


class MockWooHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args: Any) -> None:
        print(f"[{_now_iso()}] {self.address_string()} - {fmt % args}", flush=True)

    def _send_json(
        self,
        status: int,
        payload: Any,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self) -> Any:
        length = int(self.headers.get("Content-Length", "0") or "0")
        raw = self.rfile.read(length) if length > 0 else b"{}"
        if not raw:
            return {}
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        qs = parse_qs(parsed.query)

        if path == "/health":
            with STATE_LOCK:
                self._send_json(
                    200,
                    {
                        "status": "ok",
                        "service": "proj07-mock-woo",
                        "port": PORT,
                        "products_count": len(PRODUCTS),
                        "stats": {
                            "get_count": STATS["get_count"],
                            "batch_write_count": STATS["batch_write_count"],
                            "updated_skus_total": STATS["updated_skus_total"],
                            "chaos_triggered_count": STATS["chaos_triggered_count"],
                        },
                        "chaos_mode": copy.deepcopy(CHAOS_MODE),
                    },
                )
            return

        if path == "/admin/stats":
            with STATE_LOCK:
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "stats": copy.deepcopy(STATS),
                        "chaos_mode": copy.deepcopy(CHAOS_MODE),
                        "products": [copy.deepcopy(PRODUCTS[k]) for k in sorted(PRODUCTS.keys())],
                    },
                )
            return

        if path == "/wp-json/wc/v3/products":
            with STATE_LOCK:
                chaos = _check_chaos("get")
                if chaos:
                    code, hdrs, body = chaos
                    self._send_json(code, body, hdrs)
                    return
                STATS["get_count"] += 1
                items = [copy.deepcopy(PRODUCTS[k]) for k in sorted(PRODUCTS.keys())]
                sku_filter = qs.get("sku", [None])[0]
                if sku_filter:
                    items = [p for p in items if p["sku"] == sku_filter]
            self._send_json(200, items)
            return

        if path.startswith("/wp-json/wc/v3/products/"):
            tail = path.rsplit("/", 1)[-1]
            if tail.isdigit():
                pid = int(tail)
                with STATE_LOCK:
                    chaos = _check_chaos("get")
                    if chaos:
                        code, hdrs, body = chaos
                        self._send_json(code, body, hdrs)
                        return
                    STATS["get_count"] += 1
                    prod = PRODUCTS.get(pid)
                    if not prod:
                        self._send_json(404, {"code": "woocommerce_rest_product_invalid_id", "message": "Invalid ID."})
                        return
                    self._send_json(200, copy.deepcopy(prod))
                return

        self._send_json(404, {"code": "not_found", "message": f"Unknown GET path {path}"})

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"

        try:
            payload = self._read_json()
        except Exception as exc:
            self._send_json(400, {"code": "invalid_json", "message": str(exc)})
            return

        if path == "/admin/reset":
            self._send_json(200, reset_state())
            return

        if path == "/admin/mode":
            with STATE_LOCK:
                if "status_code" in payload:
                    CHAOS_MODE["status_code"] = int(payload["status_code"])
                if "retry_after" in payload:
                    CHAOS_MODE["retry_after"] = int(payload["retry_after"])
                if "remaining_failures" in payload:
                    CHAOS_MODE["remaining_failures"] = int(payload["remaining_failures"])
                if "apply_to" in payload:
                    CHAOS_MODE["apply_to"] = str(payload["apply_to"]).lower()
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "chaos_mode": copy.deepcopy(CHAOS_MODE),
                        "stats": copy.deepcopy(STATS),
                    },
                )
            return

        if path == "/wp-json/wc/v3/products/batch":
            with STATE_LOCK:
                chaos = _check_chaos("batch")
                if chaos:
                    code, hdrs, body = chaos
                    self._send_json(code, body, hdrs)
                    return

                updates = payload.get("update", [])
                if not isinstance(updates, list):
                    self._send_json(400, {"code": "invalid_batch", "message": "'update' must be an array"})
                    return

                validated_mutations: list[tuple[int, str | None, int | None]] = []
                ignored_protected_fields: list[str] = []

                for item in updates:
                    if not isinstance(item, dict) or "id" not in item:
                        continue
                    try:
                        pid = int(item["id"])
                    except (ValueError, TypeError):
                        self._send_json(400, {"code": "invalid_id", "message": f"Invalid product id: {item.get('id')!r}"})
                        return
                    if pid not in PRODUCTS:
                        continue
                    for forbidden in ("description", "images", "sale_price", "name", "sku", "status"):
                        if forbidden in item:
                            ignored_protected_fields.append(f"{pid}:{forbidden}")
                    new_price: str | None = None
                    if "regular_price" in item and item["regular_price"] is not None:
                        try:
                            new_price = _fmt_price(item["regular_price"])
                        except (ValueError, TypeError) as exc:
                            self._send_json(400, {"code": "invalid_price", "message": str(exc)})
                            return
                    new_stock: int | None = None
                    if "stock_quantity" in item and item["stock_quantity"] is not None:
                        try:
                            new_stock = int(item["stock_quantity"])
                        except (ValueError, TypeError):
                            self._send_json(
                                400,
                                {"code": "invalid_stock", "message": f"Invalid stock_quantity: {item['stock_quantity']!r}"},
                            )
                            return
                    validated_mutations.append((pid, new_price, new_stock))

                updated_records: list[dict[str, Any]] = []
                for pid, new_price, new_stock in validated_mutations:
                    prod = PRODUCTS[pid]
                    if new_price is not None:
                        prod["regular_price"] = new_price
                    if new_stock is not None:
                        prod["stock_quantity"] = new_stock
                    updated_records.append(copy.deepcopy(prod))

                STATS["batch_write_count"] += 1
                STATS["updated_skus_total"] += len(updated_records)
                STATS["last_batch_at"] = _now_iso()
                STATS["mutation_log"].append(
                    {
                        "timestamp": STATS["last_batch_at"],
                        "updated_ids": [p["id"] for p in updated_records],
                        "updated_skus": [p["sku"] for p in updated_records],
                        "ignored_protected_fields": ignored_protected_fields,
                    }
                )
                STATS["mutation_log"] = STATS["mutation_log"][-50:]

            self._send_json(200, {"update": updated_records})
            return

        self._send_json(404, {"code": "not_found", "message": f"Unknown POST path {path}"})

    def do_PUT(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        if path.startswith("/wp-json/wc/v3/products/"):
            tail = path.rsplit("/", 1)[-1]
            if tail.isdigit():
                pid = int(tail)
                try:
                    payload = self._read_json()
                except Exception as exc:
                    self._send_json(400, {"code": "invalid_json", "message": str(exc)})
                    return
                with STATE_LOCK:
                    chaos = _check_chaos("batch")
                    if chaos:
                        code, hdrs, body = chaos
                        self._send_json(code, body, hdrs)
                        return
                    prod = PRODUCTS.get(pid)
                    if not prod:
                        self._send_json(404, {"code": "woocommerce_rest_product_invalid_id", "message": "Invalid ID."})
                        return
                    new_price: str | None = None
                    if "regular_price" in payload and payload["regular_price"] is not None:
                        try:
                            new_price = _fmt_price(payload["regular_price"])
                        except (ValueError, TypeError) as exc:
                            self._send_json(400, {"code": "invalid_price", "message": str(exc)})
                            return
                    new_stock: int | None = None
                    if "stock_quantity" in payload and payload["stock_quantity"] is not None:
                        try:
                            new_stock = int(payload["stock_quantity"])
                        except (ValueError, TypeError):
                            self._send_json(
                                400,
                                {"code": "invalid_stock", "message": f"Invalid stock_quantity: {payload['stock_quantity']!r}"},
                            )
                            return
                    if new_price is not None:
                        prod["regular_price"] = new_price
                    if new_stock is not None:
                        prod["stock_quantity"] = new_stock
                    STATS["single_write_count"] += 1
                    STATS["updated_skus_total"] += 1
                    self._send_json(200, copy.deepcopy(prod))
                return
        self._send_json(404, {"code": "not_found", "message": f"Unknown PUT path {path}"})


def main() -> None:
    reset_state()
    server = ThreadingHTTPServer((HOST, PORT), MockWooHandler)
    print(f"[proj07-mock-woo] Listening on http://{HOST}:{PORT} with {len(PRODUCTS)} seeded SKUs", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
