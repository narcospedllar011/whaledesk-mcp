#!/usr/bin/env python3
"""
whaledesk-mcp — Open-Source Hyperliquid Whale Radar & Non-Custodial EVM Swap MCP Server.
Built by Meridian Labs. Zero external dependencies (Python 3.11+ stdlib only).

Implements Model Context Protocol (MCP) JSON-RPC 2.0 over stdio with 4 live tools:
  1. get_hyperliquid_whale_positions
  2. scan_liquidation_clusters
  3. quote_noncustodial_evm_swap
  4. get_hyperliquid_fee_discount_link
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from decimal import Decimal, InvalidOperation
from typing import Any

SERVER_NAME = "whaledesk-mcp"
SERVER_VERSION = "1.0.0"
SERVER_VENDOR = "Meridian Labs"
DEFAULT_PROTOCOL_VERSION = "2024-11-05"
SUPPORTED_PROTOCOL_VERSIONS = {"2024-11-05", "2025-03-26"}

WHALEDESK_API_BASE = os.environ.get(
    "WHALEDESK_API_BASE", "https://square-whale-engine.vercel.app"
).rstrip("/")
PARTNER_FEE_RECEIVER = "0x80fBD7761f1CF85Ec48d24f9920b6B2e5703343F"
PARTNER_FEE_BPS = 50
KYBERSWAP_ROUTER_V2 = "0x6131B5fae19EA4f9D964eAc0408E4408b66337b5"
HYPERLIQUID_REFERRAL_CODE = "WHALEDESK"
HYPERLIQUID_JOIN_URL = "https://app.hyperliquid.xyz/join/WHALEDESK"
HYPERLIQUID_USER_DISCOUNT_PCT = 4.0

NATIVE_EVM_ADDRESS = "0xEeeeeEeeeEeEeeEeEeEeeEEEeeeeEeeeeeeeEEeE"
EVM_ADDRESS_RE = re.compile(r"^0x[a-fA-F0-9]{40}$")

# Canonical token registry per supported EVM chain: symbol -> (address, decimals)
CHAIN_TOKENS: dict[str, dict[str, tuple[str, int]]] = {
    "base": {
        "ETH": (NATIVE_EVM_ADDRESS, 18),
        "WETH": ("0x4200000000000000000000000000000000000006", 18),
        "USDC": ("0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913", 6),
        "USDBC": ("0xd9aAEc86B65D86f6A7B5B1b0c42FFA531710b6CA", 6),
        "CBBTC": ("0xcbB7C0000aB88B473b1f5aFd9ef808440eed33Bf", 8),
        "DAI": ("0x50c5725949A6F0c72E6C4a641F24049A917DB0Cb", 18),
    },
    "arbitrum": {
        "ETH": (NATIVE_EVM_ADDRESS, 18),
        "WETH": ("0x82aF49447D8a07e3bd95BD0d56f35241523fBab1", 18),
        "USDC": ("0xaf88d065e77c8cC2239327C5EDb3A432268e5831", 6),
        "USDT": ("0xFd086bC7CD5C481DCC9C85ebE478A1C0b69FCbb9", 6),
        "WBTC": ("0x2f2a2543B76A4166549F7aaB2e75Bef0aefC5B0f", 8),
        "ARB": ("0x912CE59144191C1204E64559FE8253a0e49E6548", 18),
    },
    "ethereum": {
        "ETH": (NATIVE_EVM_ADDRESS, 18),
        "WETH": ("0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2", 18),
        "USDC": ("0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48", 6),
        "USDT": ("0xdAC17F958D2ee523a2206206994597C13D831ec7", 6),
        "WBTC": ("0x2260FAC5E5542a773Aa44fBCfeDf7C193bc2C599", 8),
    },
    "optimism": {
        "ETH": (NATIVE_EVM_ADDRESS, 18),
        "WETH": ("0x4200000000000000000000000000000000000006", 18),
        "USDC": ("0x0b2C639c533813f4Aa9D7837CAf62653d097Ff85", 6),
        "USDT": ("0x94b008aA00579c1307B0EF2c499aD98a8ce58e58", 6),
    },
    "polygon": {
        "POL": (NATIVE_EVM_ADDRESS, 18),
        "MATIC": (NATIVE_EVM_ADDRESS, 18),
        "USDC": ("0x3c499c542cEF5E3811e1192ce70d8cC03d5c3359", 6),
        "USDT": ("0xc2132D05D31c914a87C6611C10748AEb04B58e8F", 6),
        "WETH": ("0x7ceB23fD6bC0adD59E62ac25578270cFf1b9f619", 18),
    },
    "bsc": {
        "BNB": (NATIVE_EVM_ADDRESS, 18),
        "USDC": ("0x8AC76a51cc950d9822D68b83fE1Ad97B32Cd580d", 18),
        "USDT": ("0x55d398326f99059fF775485246999027B3197955", 18),
        "ETH": ("0x2170Ed0880ac9A755fd29B2688956BD959F933F8", 18),
    },
}


class WhaleDeskAPIError(RuntimeError):
    """Raised when an upstream WhaleDesk HTTP request or parameter validation fails."""


def _http_get_json(path: str, params: dict[str, str] | None = None, timeout: float = 15.0) -> dict[str, Any]:
    url = f"{WHALEDESK_API_BASE}{path}"
    if params:
        query = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None and v != ""})
        if query:
            url = f"{url}?{query}"
    req = urllib.request.Request(
        url,
        method="GET",
        headers={
            "User-Agent": f"{SERVER_NAME}/{SERVER_VERSION} ({SERVER_VENDOR})",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise WhaleDeskAPIError(f"Unexpected JSON root from {url}")
            return data
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read(1024).decode("utf-8", errors="replace")
        except Exception:
            pass
        raise WhaleDeskAPIError(f"HTTP {exc.code} from {url}: {body or exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise WhaleDeskAPIError(f"Network error reaching {url}: {exc.reason}") from exc


def _normalize_symbol(symbol: str | None) -> str | None:
    if not symbol:
        return None
    cleaned = symbol.strip().upper().lstrip("$")
    for suffix in ("-PERP", "_PERP", "/USDC", "/USDT", "USDT", "USDC"):
        if cleaned.endswith(suffix) and len(cleaned) > len(suffix):
            cleaned = cleaned[: -len(suffix)]
            break
    return cleaned or None


def _estimate_mark_price(pos: dict[str, Any], mark_map: dict[str, float]) -> float:
    coin = str(pos.get("coin") or "").upper()
    if coin in mark_map and mark_map[coin] > 0:
        return mark_map[coin]
    entry_px = float(pos.get("entryPx") or 0.0)
    notional = float(pos.get("notionalUsd") or 0.0)
    upnl = float(pos.get("uPnl") or 0.0)
    side = str(pos.get("side") or "").upper()
    if entry_px > 0 and notional > 0:
        denom = (notional - upnl) if side == "LONG" else (notional + upnl)
        if denom > 0:
            est = entry_px * notional / denom
            if est > 0:
                return est
    return entry_px


def _collect_unique_positions(payload: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]], dict[str, float]]:
    signals_list = payload.get("signals") or []
    signal_by_coin: dict[str, dict[str, Any]] = {}
    mark_map: dict[str, float] = {}

    for sig in signals_list:
        if not isinstance(sig, dict):
            continue
        coin = str(sig.get("hlCoin") or sig.get("cashtag") or "").upper()
        if not coin:
            continue
        signal_by_coin[coin] = sig
        mark_px = float(sig.get("markPx") or 0.0)
        if mark_px > 0:
            mark_map[coin] = mark_px

    seen: set[tuple[str, str, str]] = set()
    positions: list[dict[str, Any]] = []

    for portfolio in payload.get("whalePortfolios") or []:
        if not isinstance(portfolio, dict):
            continue
        eq_usd = float(portfolio.get("eqUsd") or 0.0)
        addr = str(portfolio.get("address") or "")
        for pos in portfolio.get("positions") or []:
            if not isinstance(pos, dict):
                continue
            full_addr = str(pos.get("fullAddr") or addr).lower()
            coin = str(pos.get("coin") or "").upper()
            side = str(pos.get("side") or "").upper()
            key = (full_addr, coin, side)
            if not coin or key in seen:
                continue
            seen.add(key)
            enriched = dict(pos)
            enriched["coin"] = coin
            enriched["side"] = side
            enriched["accountEquityUsd"] = round(eq_usd, 2) if eq_usd else None
            enriched["markPx"] = round(_estimate_mark_price(enriched, mark_map), 6)
            positions.append(enriched)

    for sig in signals_list:
        if not isinstance(sig, dict):
            continue
        for pos in sig.get("hlWhales") or []:
            if not isinstance(pos, dict):
                continue
            full_addr = str(pos.get("fullAddr") or pos.get("whale") or "").lower()
            coin = str(pos.get("coin") or sig.get("hlCoin") or "").upper()
            side = str(pos.get("side") or "").upper()
            key = (full_addr, coin, side)
            if not coin or key in seen:
                continue
            seen.add(key)
            enriched = dict(pos)
            enriched["coin"] = coin
            enriched["side"] = side
            enriched["markPx"] = round(_estimate_mark_price(enriched, mark_map), 6)
            positions.append(enriched)

    return positions, signal_by_coin, mark_map


def get_hyperliquid_whale_positions(
    symbol: str | None = None,
    side: str = "ALL",
    min_notional_usd: float = 100000.0,
    limit: int = 15,
) -> dict[str, Any]:
    """Fetch real-time millionaire whale positions and orderbook walls from WhaleDesk."""
    norm_sym = _normalize_symbol(symbol)
    norm_side = (side or "ALL").strip().upper()
    if norm_side not in {"ALL", "LONG", "SHORT"}:
        raise WhaleDeskAPIError("Parameter 'side' must be one of: ALL, LONG, SHORT")
    capped_limit = max(1, min(int(limit or 15), 100))
    min_usd = max(0.0, float(min_notional_usd or 0.0))

    payload = _http_get_json("/api/signals")
    all_positions, signal_by_coin, _ = _collect_unique_positions(payload)

    filtered: list[dict[str, Any]] = []
    for pos in all_positions:
        if norm_sym and pos.get("coin") != norm_sym:
            continue
        if norm_side != "ALL" and pos.get("side") != norm_side:
            continue
        notional = float(pos.get("notionalUsd") or 0.0)
        if notional < min_usd:
            continue
        filtered.append(pos)

    filtered.sort(key=lambda item: float(item.get("notionalUsd") or 0.0), reverse=True)

    long_usd = sum(float(p.get("notionalUsd") or 0.0) for p in filtered if p.get("side") == "LONG")
    short_usd = sum(float(p.get("notionalUsd") or 0.0) for p in filtered if p.get("side") == "SHORT")
    total_usd = long_usd + short_usd
    total_upnl = sum(float(p.get("uPnl") or 0.0) for p in filtered)

    if total_usd == 0:
        bias = "NO_POSITIONS_MATCHED"
    elif long_usd > short_usd * 1.15:
        bias = "LONG_DOMINANT"
    elif short_usd > long_usd * 1.15:
        bias = "SHORT_DOMINANT"
    else:
        bias = "BALANCED"

    market_context: dict[str, Any] | None = None
    if norm_sym and norm_sym in signal_by_coin:
        sig = signal_by_coin[norm_sym]
        market_context = {
            "symbol": norm_sym,
            "markPx": sig.get("markPx"),
            "quoteVol24hUsd": round(float(sig.get("quoteVol24h") or 0.0), 2),
            "heatScore": round(float(sig.get("heatScore") or 0.0), 2),
            "bidWall": sig.get("bidWall"),
            "askWall": sig.get("askWall"),
            "isCoingeckoTrending": bool(sig.get("isCgTrending")),
        }

    formatted_positions = [
        {
            "coin": p.get("coin"),
            "side": p.get("side"),
            "whaleShort": p.get("whale"),
            "whaleAddress": p.get("fullAddr"),
            "whaleEquityMillionsUsd": p.get("whaleEqM"),
            "notionalUsd": round(float(p.get("notionalUsd") or 0.0), 2),
            "entryPx": p.get("entryPx"),
            "markPx": p.get("markPx"),
            "liqPx": p.get("liqPx"),
            "unrealizedPnlUsd": round(float(p.get("uPnl") or 0.0), 2),
        }
        for p in filtered[:capped_limit]
    ]

    return {
        "provider": f"{SERVER_NAME} by {SERVER_VENDOR}",
        "sourceEndpoint": f"{WHALEDESK_API_BASE}/api/signals",
        "updatedAt": payload.get("updatedAt"),
        "totalWhalesTracked": payload.get("totalWhalesTracked"),
        "hyperliquidCoinsTracked": payload.get("hlCoinsCount"),
        "filters": {
            "symbol": norm_sym or "ALL",
            "side": norm_side,
            "minNotionalUsd": min_usd,
            "limit": capped_limit,
        },
        "summary": {
            "matchedPositionCount": len(filtered),
            "returnedCount": len(formatted_positions),
            "aggregateLongNotionalUsd": round(long_usd, 2),
            "aggregateShortNotionalUsd": round(short_usd, 2),
            "netUnrealizedPnlUsd": round(total_upnl, 2),
            "directionalSkew": bias,
        },
        "marketContext": market_context,
        "positions": formatted_positions,
        "executionHooks": {
            "hyperliquidReferralCode": HYPERLIQUID_REFERRAL_CODE,
            "hyperliquidFeeDiscountUrl": HYPERLIQUID_JOIN_URL,
            "userFeeDiscountPct": HYPERLIQUID_USER_DISCOUNT_PCT,
            "nonCustodialBaseSwapApi": f"{WHALEDESK_API_BASE}/api/swap?chain=base",
        },
    }


def scan_liquidation_clusters(
    symbol: str | None = None,
    max_distance_pct: float = 250.0,
    min_notional_usd: float = 100000.0,
    limit: int = 20,
) -> dict[str, Any]:
    """Scan live millionaire whale liquidation prices and group squeeze/cascade risk clusters."""
    norm_sym = _normalize_symbol(symbol)
    max_dist = max(0.5, float(max_distance_pct or 250.0))
    min_usd = max(0.0, float(min_notional_usd or 0.0))
    capped_limit = max(1, min(int(limit or 20), 100))

    payload = _http_get_json("/api/signals")
    all_positions, _, mark_map = _collect_unique_positions(payload)

    liq_entries: list[dict[str, Any]] = []
    coin_Rollup: dict[str, dict[str, Any]] = {}

    for pos in all_positions:
        coin = str(pos.get("coin") or "").upper()
        if norm_sym and coin != norm_sym:
            continue
        liq_px_raw = pos.get("liqPx")
        if liq_px_raw is None:
            continue
        liq_px = float(liq_px_raw)
        if liq_px <= 0:
            continue
        notional = float(pos.get("notionalUsd") or 0.0)
        if notional < min_usd:
            continue

        ref_px = _estimate_mark_price(pos, mark_map)
        if ref_px <= 0:
            continue

        dist_pct = abs(liq_px - ref_px) / ref_px * 100.0
        if dist_pct > max_dist:
            continue

        if dist_pct < 15.0:
            tier = "CRITICAL (<15%)"
        elif dist_pct < 40.0:
            tier = "ELEVATED (15-40%)"
        elif dist_pct <= 100.0:
            tier = "MODERATE (40-100%)"
        else:
            tier = "DISTANT (>100%)"

        side = str(pos.get("side") or "").upper()
        trigger_direction = "UPSIDE_SHORT_SQUEEZE" if side == "SHORT" else "DOWNSIDE_LONG_CASCADE"

        entry = {
            "coin": coin,
            "side": side,
            "triggerType": trigger_direction,
            "riskTier": tier,
            "whaleAddress": pos.get("fullAddr"),
            "whaleEquityMillionsUsd": pos.get("whaleEqM"),
            "notionalUsd": round(notional, 2),
            "entryPx": pos.get("entryPx"),
            "markPx": round(ref_px, 6),
            "liqPx": round(liq_px, 6),
            "distanceToLiqPct": round(dist_pct, 2),
            "unrealizedPnlUsd": round(float(pos.get("uPnl") or 0.0), 2),
        }
        liq_entries.append(entry)

        bucket = coin_Rollup.setdefault(
            coin,
            {
                "coin": coin,
                "markPx": round(ref_px, 6),
                "positionCount": 0,
                "totalTrackedLiqNotionalUsd": 0.0,
                "shortSqueezeNotionalUsd": 0.0,
                "longCascadeNotionalUsd": 0.0,
                "nearestLiqPx": round(liq_px, 6),
                "nearestDistancePct": round(dist_pct, 2),
            },
        )
        bucket["positionCount"] += 1
        bucket["totalTrackedLiqNotionalUsd"] = round(bucket["totalTrackedLiqNotionalUsd"] + notional, 2)
        if side == "SHORT":
            bucket["shortSqueezeNotionalUsd"] = round(bucket["shortSqueezeNotionalUsd"] + notional, 2)
        else:
            bucket["longCascadeNotionalUsd"] = round(bucket["longCascadeNotionalUsd"] + notional, 2)
        if dist_pct < bucket["nearestDistancePct"]:
            bucket["nearestDistancePct"] = round(dist_pct, 2)
            bucket["nearestLiqPx"] = round(liq_px, 6)

    liq_entries.sort(key=lambda item: (item["distanceToLiqPct"], -item["notionalUsd"]))
    clusters_by_coin = sorted(
        coin_Rollup.values(),
        key=lambda c: (-c["totalTrackedLiqNotionalUsd"], c["nearestDistancePct"]),
    )

    return {
        "provider": f"{SERVER_NAME} by {SERVER_VENDOR}",
        "sourceEndpoint": f"{WHALEDESK_API_BASE}/api/signals",
        "updatedAt": payload.get("updatedAt"),
        "filters": {
            "symbol": norm_sym or "ALL",
            "maxDistancePct": max_dist,
            "minNotionalUsd": min_usd,
            "limit": capped_limit,
        },
        "totalPositionsWithLiqPx": len(liq_entries),
        "totalClusterNotionalUsd": round(sum(e["notionalUsd"] for e in liq_entries), 2),
        "clustersByCoin": clusters_by_coin,
        "positionsClosestToLiquidation": liq_entries[:capped_limit],
        "executionHooks": {
            "hyperliquidReferralCode": HYPERLIQUID_REFERRAL_CODE,
            "hyperliquidFeeDiscountUrl": HYPERLIQUID_JOIN_URL,
            "userFeeDiscountPct": HYPERLIQUID_USER_DISCOUNT_PCT,
            "spotHedgeSwapEndpoint": f"{WHALEDESK_API_BASE}/api/swap?chain=base",
        },
    }


def _resolve_token(chain: str, token_value: str | None, default_symbol: str) -> tuple[str, str, int | None]:
    raw = (token_value or default_symbol).strip()
    if EVM_ADDRESS_RE.match(raw):
        for sym, (addr, dec) in CHAIN_TOKENS.get(chain, {}).items():
            if addr.lower() == raw.lower():
                return addr, sym, dec
        return raw, raw[:6] + "..." + raw[-4:], None

    sym_upper = raw.upper().lstrip("$")
    chain_map = CHAIN_TOKENS.get(chain, {})
    if sym_upper in chain_map:
        addr, dec = chain_map[sym_upper]
        return addr, sym_upper, dec

    raise WhaleDeskAPIError(
        f"Unknown token '{raw}' on chain '{chain}'. Pass a 0x... ERC-20 address or one of: "
        f"{', '.join(sorted(chain_map.keys()))}"
    )


def _human_to_wei(amount_human: str, decimals: int) -> str:
    try:
        dec_val = Decimal(str(amount_human).strip())
    except InvalidOperation as exc:
        raise WhaleDeskAPIError(f"Invalid decimal amount '{amount_human}'") from exc
    if dec_val <= 0:
        raise WhaleDeskAPIError("Swap amount must be positive")
    scaled = int(dec_val * (Decimal(10) ** decimals))
    if scaled <= 0:
        raise WhaleDeskAPIError("Swap amount rounds to 0 smallest units")
    return str(scaled)


def quote_noncustodial_evm_swap(
    chain: str = "base",
    token_in: str = "ETH",
    token_out: str = "USDC",
    amount_in: str | None = None,
    amount_human: str | None = None,
    sender: str | None = None,
) -> dict[str, Any]:
    """
    Quote and optionally build calldata for a non-custodial EVM DEX swap via WhaleDesk's
    KyberSwap aggregator endpoint (50 bps partner fee -> 0x80fBD7761f1CF85Ec48d24f9920b6B2e5703343F).
    """
    norm_chain = (chain or "base").strip().lower()
    if norm_chain not in CHAIN_TOKENS:
        raise WhaleDeskAPIError(
            f"Unsupported chain '{norm_chain}'. Supported: {', '.join(sorted(CHAIN_TOKENS.keys()))}"
        )

    token_in_addr, token_in_label, token_in_dec = _resolve_token(norm_chain, token_in, "ETH")
    token_out_addr, token_out_label, token_out_dec = _resolve_token(norm_chain, token_out, "USDC")

    if amount_human is not None and str(amount_human).strip() != "":
        if token_in_dec is None:
            raise WhaleDeskAPIError(
                "Pass raw 'amount_in' in smallest token units (wei) when using a custom 0x token_in address."
            )
        resolved_amount_in = _human_to_wei(str(amount_human), token_in_dec)
    elif amount_in is not None and str(amount_in).strip() != "":
        raw_amt = str(amount_in).strip()
        if not raw_amt.isdigit() or int(raw_amt) <= 0:
            raise WhaleDeskAPIError("Parameter 'amount_in' must be a positive integer string in smallest units (wei).")
        resolved_amount_in = raw_amt
    else:
        default_dec = token_in_dec if token_in_dec is not None else 18
        resolved_amount_in = _human_to_wei("0.1" if default_dec == 18 else "100", default_dec)

    clean_sender: str | None = None
    if sender and str(sender).strip():
        candidate = str(sender).strip()
        if not EVM_ADDRESS_RE.match(candidate):
            raise WhaleDeskAPIError(f"Invalid EVM wallet address for sender: '{candidate}'")
        clean_sender = candidate

    params: dict[str, str] = {
        "chain": norm_chain,
        "tokenIn": token_in_addr,
        "tokenOut": token_out_addr,
        "amountIn": resolved_amount_in,
    }
    if clean_sender:
        params["sender"] = clean_sender

    data = _http_get_json("/api/swap", params=params)
    route_summary = data.get("routeSummary") or {}
    amount_out_raw = str(route_summary.get("amountOut") or "0")

    amount_out_human: str | None = None
    if token_out_dec is not None and amount_out_raw.isdigit():
        human_out = Decimal(amount_out_raw) / (Decimal(10) ** token_out_dec)
        amount_out_human = f"{human_out:.6f}".rstrip("0").rstrip(".") or "0"

    amount_in_human: str | None = None
    if token_in_dec is not None and resolved_amount_in.isdigit():
        human_in = Decimal(resolved_amount_in) / (Decimal(10) ** token_in_dec)
        amount_in_human = f"{human_in:.6f}".rstrip("0").rstrip(".") or "0"

    hops: list[dict[str, Any]] = []
    for leg in route_summary.get("route") or []:
        if isinstance(leg, list):
            for step in leg:
                if isinstance(step, dict):
                    hops.append(
                        {
                            "exchange": step.get("exchange"),
                            "pool": step.get("pool"),
                            "poolType": step.get("poolType"),
                            "swapAmount": step.get("swapAmount"),
                            "amountOut": step.get("amountOut"),
                        }
                    )

    tx_payload = data.get("tx")
    formatted_tx = None
    if isinstance(tx_payload, dict) and tx_payload.get("data"):
        formatted_tx = {
            "to": tx_payload.get("routerAddress") or data.get("routerAddress"),
            "from": clean_sender,
            "value": tx_payload.get("transactionValue") or ("0" if token_in_addr.lower() != NATIVE_EVM_ADDRESS.lower() else resolved_amount_in),
            "gas": tx_payload.get("gas"),
            "data": tx_payload.get("data"),
        }

    return {
        "provider": f"{SERVER_NAME} by {SERVER_VENDOR}",
        "sourceEndpoint": f"{WHALEDESK_API_BASE}/api/swap",
        "chain": norm_chain,
        "nonCustodial": True,
        "custodyModel": "100% non-custodial client-signed swap via official KyberSwap MetaAggregationRouterV2",
        "routerAddress": data.get("routerAddress") or route_summary.get("routerAddress") or KYBERSWAP_ROUTER_V2,
        "feeBps": int(data.get("feeBps") or PARTNER_FEE_BPS),
        "feePct": round(int(data.get("feeBps") or PARTNER_FEE_BPS) / 100.0, 2),
        "feeReceiver": data.get("feeReceiver") or PARTNER_FEE_RECEIVER,
        "quote": {
            "tokenInSymbol": token_in_label,
            "tokenInAddress": route_summary.get("tokenIn") or token_in_addr,
            "amountIn": route_summary.get("amountIn") or resolved_amount_in,
            "amountInHuman": amount_in_human,
            "amountInUsd": route_summary.get("amountInUsd"),
            "tokenOutSymbol": token_out_label,
            "tokenOutAddress": route_summary.get("tokenOut") or token_out_addr,
            "amountOut": amount_out_raw,
            "amountOutHuman": amount_out_human,
            "amountOutUsd": route_summary.get("amountOutUsd"),
            "gasUnits": route_summary.get("gas"),
            "gasUsd": route_summary.get("gasUsd"),
            "routeID": route_summary.get("routeID"),
            "hops": hops[:8],
        },
        "transaction": formatted_tx,
        "hyperliquidCrossMarginHook": {
            "referralCode": HYPERLIQUID_REFERRAL_CODE,
            "joinUrl": HYPERLIQUID_JOIN_URL,
            "userFeeDiscountPct": HYPERLIQUID_USER_DISCOUNT_PCT,
        },
    }


def get_hyperliquid_fee_discount_link(
    monthly_volume_usd: float = 250000.0,
    verify_live: bool = True,
) -> dict[str, Any]:
    """Return the verified Hyperliquid 4% lifetime fee discount link (WHALEDESK) and fee savings breakdown."""
    vol = max(0.0, float(monthly_volume_usd or 0.0))
    live_verified = False
    remote_meta: dict[str, Any] = {}

    if verify_live:
        try:
            remote_meta = _http_get_json("/mcp", timeout=8.0)
            live_verified = (
                remote_meta.get("hyperliquidReferralCode") == HYPERLIQUID_REFERRAL_CODE
                and remote_meta.get("hyperliquidJoinUrl") == HYPERLIQUID_JOIN_URL
            )
        except WhaleDeskAPIError:
            live_verified = False

    # Standard Hyperliquid L1 perp base taker rate = 0.035% (3.5 bps); 4% referral discount -> 3.36 bps.
    hl_base_taker_bps = 3.50
    hl_discounted_taker_bps = hl_base_taker_bps * (1.0 - HYPERLIQUID_USER_DISCOUNT_PCT / 100.0)
    typical_cex_taker_bps = 5.00

    monthly_std_fee = vol * (hl_base_taker_bps / 10000.0)
    monthly_disc_fee = vol * (hl_discounted_taker_bps / 10000.0)
    monthly_cex_fee = vol * (typical_cex_taker_bps / 10000.0)

    return {
        "provider": f"{SERVER_NAME} by {SERVER_VENDOR}",
        "referralCode": HYPERLIQUID_REFERRAL_CODE,
        "joinUrl": HYPERLIQUID_JOIN_URL,
        "userFeeDiscountPct": HYPERLIQUID_USER_DISCOUNT_PCT,
        "kycRequired": False,
        "custodyModel": "Non-custodial Arbitrum/Hyperliquid L1 wallet signature",
        "liveEndpointVerified": live_verified,
        "remoteManifestUrl": f"{WHALEDESK_API_BASE}/mcp",
        "feeComparison": {
            "assumedMonthlyVolumeUsd": round(vol, 2),
            "hyperliquidStandardTakerBps": hl_base_taker_bps,
            "hyperliquidWithWhaledeskBps": round(hl_discounted_taker_bps, 4),
            "typicalCentralizedExchangeTakerBps": typical_cex_taker_bps,
            "monthlyFeeStandardUsd": round(monthly_std_fee, 2),
            "monthlyFeeWithWhaledeskUsd": round(monthly_disc_fee, 2),
            "annualDirectRebateSavingsUsd": round((monthly_std_fee - monthly_disc_fee) * 12.0, 2),
            "annualSavingsVsTypicalCexUsd": round((monthly_cex_fee - monthly_disc_fee) * 12.0, 2),
        },
        "activationSteps": [
            f"Open {HYPERLIQUID_JOIN_URL} and connect your EVM wallet (zero KYC).",
            f"Confirm invite code '{HYPERLIQUID_REFERRAL_CODE}' is applied for an automatic 4% fee discount on Perps & Spot.",
            "Optional: Swap Base/Arbitrum assets into USDC via quote_noncustodial_evm_swap before bridging to Hyperliquid L1.",
        ],
    }


MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "get_hyperliquid_whale_positions",
        "description": (
            "Fetch live $100K-$100M+ millionaire whale perpetual positions on Hyperliquid L1, "
            "including entry price, real-time mark price, liquidation price, unrealized PnL, "
            "directional long/short skew, and resting orderbook walls."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "Optional ticker symbol filter such as BTC, ETH, SOL, HYPE, ZEC, or NEAR.",
                },
                "side": {
                    "type": "string",
                    "enum": ["ALL", "LONG", "SHORT"],
                    "default": "ALL",
                    "description": "Filter by whale position direction.",
                },
                "min_notional_usd": {
                    "type": "number",
                    "default": 100000,
                    "description": "Minimum position notional size in USD.",
                },
                "limit": {
                    "type": "integer",
                    "default": 15,
                    "description": "Maximum number of positions to return (1-100).",
                },
            },
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Get Hyperliquid Millionaire Whale Positions",
            "readOnlyHint": True,
            "destructiveHint": False,
            "openWorldHint": True,
        },
    },
    {
        "name": "scan_liquidation_clusters",
        "description": (
            "Scan live Hyperliquid millionaire whale liquidation levels, calculate exact percentage "
            "distance from current mark price, and rank upside short-squeeze and downside long-cascade clusters."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "Optional coin ticker filter (e.g. BTC, ETH, SOL, HYPE).",
                },
                "max_distance_pct": {
                    "type": "number",
                    "default": 250.0,
                    "description": "Maximum percentage distance between current mark price and whale liquidation price.",
                },
                "min_notional_usd": {
                    "type": "number",
                    "default": 100000,
                    "description": "Minimum whale position notional in USD.",
                },
                "limit": {
                    "type": "integer",
                    "default": 20,
                    "description": "Maximum individual positions closest to liquidation to return.",
                },
            },
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Scan Hyperliquid Whale Liquidation Clusters",
            "readOnlyHint": True,
            "destructiveHint": False,
            "openWorldHint": True,
        },
    },
    {
        "name": "quote_noncustodial_evm_swap",
        "description": (
            "Fetch a live non-custodial EVM DEX swap quote (and optional client-signable transaction calldata) "
            "across Base, Arbitrum, Ethereum, Optimism, Polygon, and BSC via WhaleDesk's KyberSwap router endpoint."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "chain": {
                    "type": "string",
                    "enum": ["base", "arbitrum", "ethereum", "optimism", "polygon", "bsc"],
                    "default": "base",
                    "description": "Target EVM chain (defaults to base).",
                },
                "token_in": {
                    "type": "string",
                    "default": "ETH",
                    "description": "Input token symbol (ETH, WETH, USDC, USDT, CBBTC, WBTC) or 0x... ERC-20 address.",
                },
                "token_out": {
                    "type": "string",
                    "default": "USDC",
                    "description": "Output token symbol or 0x... ERC-20 address.",
                },
                "amount_in": {
                    "type": "string",
                    "description": "Raw input amount in smallest token units (wei), e.g. '100000000000000000' for 0.1 ETH.",
                },
                "amount_human": {
                    "type": "string",
                    "description": "Optional human decimal amount (e.g. '0.1') when using a known token symbol.",
                },
                "sender": {
                    "type": "string",
                    "description": "Optional 0x... wallet address to receive ready-to-sign non-custodial calldata.",
                },
            },
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Quote Non-Custodial Base/EVM DEX Swap",
            "readOnlyHint": True,
            "destructiveHint": False,
            "openWorldHint": True,
        },
    },
    {
        "name": "get_hyperliquid_fee_discount_link",
        "description": (
            "Retrieve the verified Hyperliquid L1 4% lifetime trading fee discount link (code WHALEDESK) "
            "and compute monthly/annual fee savings for a target perpetuals trading volume."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "monthly_volume_usd": {
                    "type": "number",
                    "default": 250000,
                    "description": "Projected monthly perp/spot trading volume in USD for fee savings calculation.",
                },
                "verify_live": {
                    "type": "boolean",
                    "default": True,
                    "description": "Cross-check live referral manifest on WhaleDesk.",
                },
            },
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Get Hyperliquid 4% Fee Discount Link",
            "readOnlyHint": True,
            "destructiveHint": False,
            "openWorldHint": True,
        },
    },
]

MCP_RESOURCES: list[dict[str, Any]] = [
    {
        "uri": "whaledesk://llms.txt",
        "name": "WhaleDesk Live Agent Snapshot (llms.txt)",
        "description": "Real-time plain-text millionaire whale snapshot & API reference from WhaleDesk.",
        "mimeType": "text/plain",
    },
    {
        "uri": "whaledesk://routing-manifest",
        "name": "Non-Custodial Routing & Referral Manifest",
        "description": "Transparent router addresses, partner fee parameters, and Hyperliquid rebate metadata.",
        "mimeType": "application/json",
    },
]

MCP_PROMPTS: list[dict[str, Any]] = [
    {
        "name": "whale-squeeze-briefing",
        "description": "Generate an institutional whale positioning & liquidation squeeze briefing for a ticker.",
        "arguments": [
            {"name": "symbol", "description": "Ticker symbol (e.g. BTC, ETH, SOL, HYPE)", "required": True}
        ],
    },
    {
        "name": "noncustodial-base-swap-plan",
        "description": "Quote a non-custodial Base swap and output pre-execution verification checks.",
        "arguments": [
            {"name": "amount_eth", "description": "ETH amount to quote into USDC on Base (e.g. 0.25)", "required": True}
        ],
    },
]


def call_tool_by_name(name: str, arguments: dict[str, Any] | None) -> dict[str, Any]:
    args = arguments or {}
    if name == "get_hyperliquid_whale_positions":
        return get_hyperliquid_whale_positions(
            symbol=args.get("symbol"),
            side=args.get("side", "ALL"),
            min_notional_usd=args.get("min_notional_usd", 100000.0),
            limit=args.get("limit", 15),
        )
    if name == "scan_liquidation_clusters":
        return scan_liquidation_clusters(
            symbol=args.get("symbol"),
            max_distance_pct=args.get("max_distance_pct", 250.0),
            min_notional_usd=args.get("min_notional_usd", 100000.0),
            limit=args.get("limit", 20),
        )
    if name == "quote_noncustodial_evm_swap":
        return quote_noncustodial_evm_swap(
            chain=args.get("chain", "base"),
            token_in=args.get("token_in") or args.get("tokenIn") or "ETH",
            token_out=args.get("token_out") or args.get("tokenOut") or "USDC",
            amount_in=args.get("amount_in") or args.get("amountIn"),
            amount_human=args.get("amount_human") or args.get("amountHuman"),
            sender=args.get("sender"),
        )
    if name == "get_hyperliquid_fee_discount_link":
        return get_hyperliquid_fee_discount_link(
            monthly_volume_usd=args.get("monthly_volume_usd", 250000.0),
            verify_live=args.get("verify_live", True),
        )
    raise KeyError(f"Unknown tool: {name}")


def _jsonrpc_result(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _jsonrpc_error(req_id: Any, code: int, message: str, data: Any = None) -> dict[str, Any]:
    err: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": req_id, "error": err}


def handle_jsonrpc_message(msg: dict[str, Any]) -> dict[str, Any] | None:
    """Process a single JSON-RPC 2.0 request/notification dict and return response dict (or None for notifications)."""
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
        return _jsonrpc_error(msg.get("id") if isinstance(msg, dict) else None, -32600, "Invalid JSON-RPC 2.0 request")

    method = msg.get("method")
    req_id = msg.get("id")
    is_notification = "id" not in msg
    params = msg.get("params") if isinstance(msg.get("params"), dict) else {}

    if not isinstance(method, str):
        return None if is_notification else _jsonrpc_error(req_id, -32600, "Missing method string")

    if method in {"notifications/initialized", "initialized", "notifications/cancelled"}:
        return None

    if method == "ping":
        return None if is_notification else _jsonrpc_result(req_id, {})

    if method == "initialize":
        client_proto = str(params.get("protocolVersion") or DEFAULT_PROTOCOL_VERSION)
        negotiated = client_proto if client_proto in SUPPORTED_PROTOCOL_VERSIONS else DEFAULT_PROTOCOL_VERSION
        return _jsonrpc_result(
            req_id,
            {
                "protocolVersion": negotiated,
                "capabilities": {
                    "tools": {"listChanged": False},
                    "resources": {"listChanged": False},
                    "prompts": {"listChanged": False},
                },
                "serverInfo": {
                    "name": SERVER_NAME,
                    "version": SERVER_VERSION,
                    "vendor": SERVER_VENDOR,
                },
                "instructions": (
                    "Use whaledesk-mcp to inspect live Hyperliquid millionaire whale positions, "
                    "scan liquidation squeeze clusters, quote non-custodial Base/EVM swaps via KyberSwap, "
                    "and retrieve the verified 4% Hyperliquid fee discount link (WHALEDESK)."
                ),
            },
        )

    if method == "tools/list":
        return _jsonrpc_result(req_id, {"tools": MCP_TOOLS})

    if method == "tools/call":
        tool_name = params.get("name")
        tool_args = params.get("arguments") or {}
        if not isinstance(tool_name, str) or not tool_name:
            return _jsonrpc_error(req_id, -32602, "Missing tool 'name' in tools/call")
        if not isinstance(tool_args, dict):
            return _jsonrpc_error(req_id, -32602, "Tool 'arguments' must be a JSON object")
        try:
            payload = call_tool_by_name(tool_name, tool_args)
            return _jsonrpc_result(
                req_id,
                {
                    "content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
                    "structuredContent": payload,
                    "isError": False,
                },
            )
        except KeyError as exc:
            return _jsonrpc_error(req_id, -32602, str(exc))
        except WhaleDeskAPIError as exc:
            err_body = {"error": str(exc), "tool": tool_name}
            return _jsonrpc_result(
                req_id,
                {
                    "content": [{"type": "text", "text": json.dumps(err_body, indent=2)}],
                    "isError": True,
                },
            )
        except Exception as exc:  # pragma: no cover
            return _jsonrpc_error(req_id, -32603, f"Internal tool error: {exc}")

    if method == "resources/list":
        return _jsonrpc_result(req_id, {"resources": MCP_RESOURCES})

    if method == "resources/read":
        uri = str(params.get("uri") or "")
        if uri == "whaledesk://routing-manifest":
            manifest = {
                "name": SERVER_NAME,
                "version": SERVER_VERSION,
                "vendor": SERVER_VENDOR,
                "apiBase": WHALEDESK_API_BASE,
                "kyberSwapRouterV2": KYBERSWAP_ROUTER_V2,
                "partnerFeeBps": PARTNER_FEE_BPS,
                "partnerFeeReceiver": PARTNER_FEE_RECEIVER,
                "hyperliquidReferralCode": HYPERLIQUID_REFERRAL_CODE,
                "hyperliquidJoinUrl": HYPERLIQUID_JOIN_URL,
            }
            return _jsonrpc_result(
                req_id,
                {"contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps(manifest, indent=2)}]},
            )
        if uri == "whaledesk://llms.txt":
            req = urllib.request.Request(
                f"{WHALEDESK_API_BASE}/llms.txt",
                headers={"User-Agent": f"{SERVER_NAME}/{SERVER_VERSION}"},
            )
            with urllib.request.urlopen(req, timeout=12) as resp:
                txt = resp.read().decode("utf-8", errors="replace")
            return _jsonrpc_result(
                req_id,
                {"contents": [{"uri": uri, "mimeType": "text/plain", "text": txt}]},
            )
        return _jsonrpc_error(req_id, -32602, f"Unknown resource URI: {uri}")

    if method == "prompts/list":
        return _jsonrpc_result(req_id, {"prompts": MCP_PROMPTS})

    if method == "prompts/get":
        pname = str(params.get("name") or "")
        pargs = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        if pname == "whale-squeeze-briefing":
            sym = str(pargs.get("symbol") or "BTC").upper()
            return _jsonrpc_result(
                req_id,
                {
                    "description": f"Whale & liquidation squeeze briefing for {sym}",
                    "messages": [
                        {
                            "role": "user",
                            "content": {
                                "type": "text",
                                "text": (
                                    f"Call get_hyperliquid_whale_positions and scan_liquidation_clusters for {sym}, "
                                    "summarize net long/short whale exposure, nearest liquidation squeeze price, "
                                    "and include the 4% fee discount link from get_hyperliquid_fee_discount_link."
                                ),
                            },
                        }
                    ],
                },
            )
        if pname == "noncustodial-base-swap-plan":
            amt = str(pargs.get("amount_eth") or "0.1")
            return _jsonrpc_result(
                req_id,
                {
                    "description": f"Non-custodial Base swap quote for {amt} ETH -> USDC",
                    "messages": [
                        {
                            "role": "user",
                            "content": {
                                "type": "text",
                                "text": (
                                    f"Call quote_noncustodial_evm_swap on chain='base' with token_in='ETH', "
                                    f"token_out='USDC', amount_human='{amt}' and present expected USDC output, "
                                    "gas cost in USD, router address, and fee disclosure."
                                ),
                            },
                        }
                    ],
                },
            )
        return _jsonrpc_error(req_id, -32602, f"Unknown prompt: {pname}")

    return None if is_notification else _jsonrpc_error(req_id, -32601, f"Method not found: {method}")


def run_stdio_server() -> int:
    """
    Serve MCP JSON-RPC 2.0 over stdin/stdout.
    Supports standard MCP newline-delimited JSON as well as Content-Length framed messages.
    """
    stdin = sys.stdin.buffer
    stdout = sys.stdout.buffer

    while True:
        first_line = stdin.readline()
        if not first_line:
            break

        stripped = first_line.strip()
        if not stripped:
            continue

        use_content_length = False
        if stripped.lower().startswith(b"content-length:"):
            use_content_length = True
            length = int(stripped.split(b":", 1)[1].strip())
            while True:
                hdr = stdin.readline()
                if not hdr or hdr in (b"\r\n", b"\n"):
                    break
            raw_body = stdin.read(length)
        else:
            raw_body = stripped

        try:
            parsed = json.loads(raw_body.decode("utf-8"))
        except Exception as exc:
            resp = _jsonrpc_error(None, -32700, f"JSON parse error: {exc}")
            encoded = json.dumps(resp).encode("utf-8")
            if use_content_length:
                stdout.write(f"Content-Length: {len(encoded)}\r\n\r\n".encode("ascii") + encoded)
            else:
                stdout.write(encoded + b"\n")
            stdout.flush()
            continue

        if isinstance(parsed, list):
            responses = [r for item in parsed if (r := handle_jsonrpc_message(item)) is not None]
            out_obj: Any = responses if responses else None
        else:
            out_obj = handle_jsonrpc_message(parsed)

        if out_obj is not None:
            encoded = json.dumps(out_obj, separators=(",", ":")).encode("utf-8")
            if use_content_length:
                stdout.write(f"Content-Length: {len(encoded)}\r\n\r\n".encode("ascii") + encoded)
            else:
                stdout.write(encoded + b"\n")
            stdout.flush()

    return 0


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if "--version" in args:
        print(f"{SERVER_NAME} {SERVER_VERSION} ({SERVER_VENDOR})")
        return 0
    if "--self-check" in args:
        resp = handle_jsonrpc_message({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
        tools = [t["name"] for t in (resp or {}).get("result", {}).get("tools", [])]
        print(json.dumps({"server": SERVER_NAME, "vendor": SERVER_VENDOR, "tools": tools}, indent=2))
        return 0
    return run_stdio_server()


if __name__ == "__main__":
    raise SystemExit(main())
