"""Zoya Finance API client — halal stock screening for Indian markets (NSE).

GraphQL endpoint: https://sandbox-api.zoya.finance/graphql
Docs: https://developer.zoya.finance/docs
Attribution: Data provided by Zoya (https://zoya.finance/api)
"""
import time
import urllib.request
import json
import threading
from typing import Optional, List, Dict

import config

_cache: dict = {}
_cache_lock = threading.Lock()
CACHE_TTL = 3600  # 1 hour


def _gql(query: str, variables: Optional[dict] = None) -> dict:
    if not config.ZOYA_API_KEY:
        raise RuntimeError("ZOYA_API_KEY not set in .env")

    payload = json.dumps({"query": query, "variables": variables or {}}).encode()
    req = urllib.request.Request(
        config.ZOYA_API_URL,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": config.ZOYA_API_KEY,
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        result = json.loads(resp.read())

    if "errors" in result:
        raise RuntimeError(f"Zoya API error: {result['errors']}")
    return result["data"]


# ── GraphQL queries (schema-verified via introspection) ────────────────────

_Q_REPORTS = """
query IndiaStocks($nextToken: String) {
  advancedCompliance {
    reports(input: {
      region: "IN"
      methodology: AAOIFI
      limit: 500
      nextToken: $nextToken
    }) {
      nextToken
      items {
        symbol
        rawSymbol
        name
        exchange
        status
        reportDate
        businessScreen
        financialScreen
        purificationRatio
        compliantRevenue
        nonCompliantRevenue
        questionableRevenue
      }
    }
  }
}
"""

_Q_SINGLE = """
query SingleStock($symbol: String!, $region: String!) {
  advancedCompliance {
    report(input: { symbol: $symbol, region: $region, methodology: AAOIFI }) {
      symbol
      rawSymbol
      name
      exchange
      status
      reportDate
      businessScreen
      financialScreen
      purificationRatio
      compliantRevenue
      nonCompliantRevenue
      questionableRevenue
    }
  }
}
"""

_Q_REGIONS = """
query {
  advancedCompliance {
    regions
  }
}
"""


# ── Public API ─────────────────────────────────────────────────────────────

def fetch_all_india_stocks() -> List[dict]:
    """Fetch every Indian stock from Zoya (all statuses) with pagination."""
    cache_key = "india_all"
    with _cache_lock:
        entry = _cache.get(cache_key)
        if entry and time.time() - entry["ts"] < CACHE_TTL:
            return entry["data"]

    all_reports = []
    next_token = None

    while True:
        data = _gql(_Q_REPORTS, {"nextToken": next_token})
        page = data["advancedCompliance"]["reports"]
        all_reports.extend(page["items"])
        next_token = page.get("nextToken")
        if not next_token:
            break
        time.sleep(0.12)  # stay under 10 req/s

    with _cache_lock:
        _cache[cache_key] = {"ts": time.time(), "data": all_reports}

    return all_reports


def fetch_halal_india_stocks() -> List[dict]:
    """Return only COMPLIANT Indian stocks."""
    return [s for s in fetch_all_india_stocks() if s["status"] == "COMPLIANT"]


def build_halal_set(universe: List[str]) -> Dict[str, dict]:
    """Cross-check our universe against Zoya's full India list.

    Returns { NSE_SYMBOL: report_dict } for every matched symbol.
    Uses the bulk fetch rather than one-by-one lookups.
    """
    cache_key = "halal_set_" + ",".join(sorted(universe))
    with _cache_lock:
        entry = _cache.get(cache_key)
        if entry and time.time() - entry["ts"] < CACHE_TTL:
            return entry["data"]

    all_stocks = fetch_all_india_stocks()

    # Zoya symbols are like "RELIANCE-IS"; strip suffix to match NSE tickers
    zoya_map: Dict[str, dict] = {}
    for r in all_stocks:
        bare = r["symbol"].split("-")[0].upper()
        zoya_map[bare] = r
        # also index by rawSymbol in case it differs
        if r.get("rawSymbol"):
            zoya_map[r["rawSymbol"].upper()] = r

    result = {sym: zoya_map[sym.upper()] for sym in universe if sym.upper() in zoya_map}

    with _cache_lock:
        _cache[cache_key] = {"ts": time.time(), "data": result}

    return result


def supported_regions() -> List[str]:
    data = _gql(_Q_REGIONS)
    return data["advancedCompliance"]["regions"]


def invalidate_cache() -> None:
    with _cache_lock:
        _cache.clear()
