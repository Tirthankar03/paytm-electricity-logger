#!/usr/bin/env python3
"""Paytm APDCL Electricity Collector POC

Run: python collector.py
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime
from typing import Any, Dict, List, Optional

import requests
from dotenv import load_dotenv


EXIT_SUCCESS = 0
EXIT_CONFIG = 1
EXIT_AUTH = 2
EXIT_FORBIDDEN = 3
EXIT_BAD_RESPONSE = 4
EXIT_NETWORK = 5


def load_config() -> Dict[str, str]:
    load_dotenv()
    consumer = os.getenv("PAYTM_CONSUMER_NUMBER", "")
    cookies = os.getenv("PAYTM_COOKIES", "")
    if not consumer or not cookies:
        print("Configuration error: PAYTM_CONSUMER_NUMBER or PAYTM_COOKIES missing in .env")
        sys.exit(EXIT_CONFIG)
    return {"consumer": consumer.strip(), "cookies": cookies.strip()}


def parse_cookies(cookie_header: str) -> Dict[str, str]:
    parts = [p.strip() for p in cookie_header.split(";") if p.strip()]
    cookies: Dict[str, str] = {}
    for part in parts:
        if "=" in part:
            k, v = part.split("=", 1)
            cookies[k.strip()] = v.strip()
    return cookies


def mask_consumer(consumer: str) -> str:
    s = consumer.strip()
    if len(s) <= 4:
        return "****"
    return "*" * (len(s) - 4) + s[-4:]


def build_headers(cookies: Dict[str, str]) -> Dict[str, str]:
    xsrf = cookies.get("XSRF-TOKEN") or cookies.get("XSRF_TOKEN")
    headers = {
        "accept": "*/*",
        "accept-language": "en-US,en;q=0.5",
        "cache-control": "no-cache",
        "content-type": "application/json; charset=utf-8",
        "origin": "https://paytm.com",
        "referer": "https://paytm.com/electricity-bill-payment",
        "user-agent": "python-requests/2.x",
    }
    if xsrf:
        headers["x-xsrf-token"] = xsrf
        headers["x-csrf-token"] = xsrf
    return headers


def build_body(consumer: str) -> Dict[str, Any]:
    return {
        "cart_items": [
            {
                "product_id": 467045322,
                "qty": 1,
                "configuration": {"price": "100", "recharge_number": consumer},
                "meta_data": {
                    "state": "Assam",
                    "board": "Assam Power Distribution Company Ltd. (APDCL)",
                    "district": "Meter Recharge",
                    "sub_district": "N/A",
                    "sub_division": "N/A",
                    "protection_url": "https://paytm.com/protection/v2/public/attachment/policies?categoryId=26",
                    "newVerify": True,
                },
            }
        ]
    }


QUERY_PARAMS = {
    "payment_info": "1",
    "native_withdraw": "1",
    "payment_info_version": "5",
    "platform_info": "v1",
    "channel": "web",
    "version": "2",
    "child_site_id": "1",
    "site_id": "1",
    "locale": "en-in",
    "client": "WEB",
}


def sanitize_snippet(s: str, max_len: int = 200) -> str:
    snippet = s[:max_len]
    # redact long tokens (naive): sequences of 10+ non-space chars
    return re.sub(r"[^\s]{10,}", "<REDACTED>", snippet)


def find_display_values(data: Dict[str, Any]) -> List[Dict[str, str]]:
    found: List[Dict[str, str]] = []
    cart = data.get("cart") or {}
    items = cart.get("cart_items") or []
    for item in items:
        svc = item.get("service_options") or {}
        actions = svc.get("actions") or []
        for action in actions:
            dvals = action.get("displayValues") or []
            for dv in dvals:
                if isinstance(dv, dict) and "label" in dv and "value" in dv:
                    found.append({"label": dv.get("label"), "value": dv.get("value")})
    return found


def parse_paytm_response(resp_json: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    display_values = find_display_values(resp_json)
    if not display_values:
        return None
    mapping: Dict[str, str] = {}
    for dv in display_values:
        mapping[dv["label"]] = dv["value"]

    result: Dict[str, Any] = {}
    result["current_meter_balance"] = mapping.get("Current Meter Balance")
    result["last_month_consumption"] = mapping.get("Last Month Consumption")
    result["apdcl_transaction_id"] = mapping.get("APDCL Transaction ID") or mapping.get("APDCL Transaction Id")

    # operator and consumer
    try:
        item0 = resp_json.get("cart", {}).get("cart_items", [])[0]
        title = None
        operator = None
        svc_actions = item0.get("service_options", {}).get("actions", [])
        if svc_actions:
            tb = svc_actions[0].get("titleBar") or {}
            title = tb.get("title")
            operator = tb.get("subTitle")
        if not operator:
            operator = item0.get("meta_data", {}).get("board") or item0.get("brand")
        result["consumer"] = title or item0.get("configuration", {}).get("recharge_number")
        result["operator"] = operator
    except Exception:
        pass

    return result


def pretty_print(result: Dict[str, Any], consumer_masked: str, status: str) -> None:
    print("=" * 40)
    print("Paytm APDCL Electricity Collector")
    print("=" * 40)
    print()
    print(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Consumer: {consumer_masked}")
    print(f"Operator: {result.get('operator', 'Unknown')}")
    print()
    bal = result.get("current_meter_balance")
    if bal is not None:
        try:
            bal_f = float(bal)
            print(f"Current Meter Balance: ₹{bal_f:,.2f}")
        except Exception:
            print(f"Current Meter Balance: {bal}")
    lmc = result.get("last_month_consumption")
    if lmc is not None:
        print(f"Last Month Consumption: {lmc}")
    tx = result.get("apdcl_transaction_id")
    if tx:
        print(f"APDCL Transaction ID: {tx}")
    print()
    print(f"Status: {status}")
    print("=" * 40)


def main() -> None:
    cfg = load_config()
    consumer = cfg["consumer"]
    cookies_raw = cfg["cookies"]
    cookies = parse_cookies(cookies_raw)
    headers = build_headers(cookies)

    url = "https://paytm.com/v1/api/shopcart/recharge/verify"
    body = build_body(consumer)

    # Log basic info
    ts = datetime.now().isoformat()
    print(f"[{ts}] Sending request to Paytm...")

    try:
        resp = requests.post(url, params=QUERY_PARAMS, headers=headers, cookies=cookies, json=body, timeout=15)
    except requests.RequestException as exc:
        print(f"NETWORK ERROR: {exc}")
        sys.exit(EXIT_NETWORK)

    # Basic logging
    content_type = resp.headers.get("Content-Type", "")
    print(f"HTTP {resp.status_code} | Content-Type: {content_type} | Response length: {len(resp.content)} bytes")

    if resp.status_code == 401:
        print("SESSION INVALID / UNAUTHORIZED")
        sys.exit(EXIT_AUTH)
    if resp.status_code == 403:
        print("REQUEST BLOCKED / FORBIDDEN")
        sys.exit(EXIT_FORBIDDEN)

    # Try parse JSON
    try:
        resp_json = resp.json()
    except ValueError:
        print("UNEXPECTED RESPONSE")
        snippet = sanitize_snippet(resp.text)
        print(f"HTTP Status: {resp.status_code}")
        print(f"Content-Type: {content_type}")
        print(f"Response length: {len(resp.content)} bytes")
        print(f"Snippet: {snippet}")
        sys.exit(EXIT_BAD_RESPONSE)

    parsed = parse_paytm_response(resp_json)
    if not parsed:
        print("PAYTM RESPONSE FORMAT CHANGED OR METER DATA NOT FOUND")
        # safe summary of top-level keys
        keys = list(resp_json.keys())
        print(f"Top-level JSON keys: {keys}")
        sys.exit(EXIT_BAD_RESPONSE)

    consumer_masked = mask_consumer(parsed.get("consumer") or consumer)
    pretty_print(parsed, consumer_masked, "SUCCESS")
    sys.exit(EXIT_SUCCESS)


if __name__ == "__main__":
    main()
