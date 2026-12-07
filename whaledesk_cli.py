#!/usr/bin/env python3
"""
whaledesk_cli.py — Command-Line Interface for WhaleDesk MCP tools.
Built by Meridian Labs. Zero external dependencies (Python 3.11+ stdlib only).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

from mcp_server import (
    SERVER_NAME,
    SERVER_VENDOR,
    SERVER_VERSION,
    WhaleDeskAPIError,
    get_hyperliquid_fee_discount_link,
    get_hyperliquid_whale_positions,
    quote_noncustodial_evm_swap,
    scan_liquidation_clusters,
)


def _fmt_usd(val: Any) -> str:
    try:
        num = float(val or 0.0)
    except (TypeError, ValueError):
        return "$0.00"
    sign = "-" if num < 0 else ""
    abs_n = abs(num)
    if abs_n >= 1_000_000:
        return f"{sign}${abs_n / 1_000_000:,.2f}M"
    if abs_n >= 1_000:
        return f"{sign}${abs_n / 1_000:,.1f}K"
    return f"{sign}${abs_n:,.2f}"


def _print_whales(data: dict[str, Any]) -> None:
    summary = data.get("summary") or {}
    print(f"WhaleDesk Live Hyperliquid Radar ({SERVER_VENDOR}) — Updated: {data.get('updatedAt')}")
    print(
        f"Tracked Whales: {data.get('totalWhalesTracked')} | Matched: {summary.get('matchedPositionCount')} | "
        f"Long: {_fmt_usd(summary.get('aggregateLongNotionalUsd'))} | "
        f"Short: {_fmt_usd(summary.get('aggregateShortNotionalUsd'))} | "
        f"Skew: {summary.get('directionalSkew')}"
    )
    print("-" * 92)
    print(f"{'COIN':<7} {'SIDE':<6} {'NOTIONAL':>12} {'ENTRY':>13} {'MARK':>13} {'LIQ PX':>13} {'UPNL':>12}  {'WHALE'}")
    print("-" * 92)
    for pos in data.get("positions") or []:
        liq_str = f"{pos['liqPx']:.4f}" if isinstance(pos.get("liqPx"), (int, float)) else "cross/none"
        entry_str = f"{float(pos.get('entryPx') or 0):.4f}"
        mark_str = f"{float(pos.get('markPx') or 0):.4f}"
        print(
            f"{str(pos.get('coin')):<7} {str(pos.get('side')):<6} "
            f"{_fmt_usd(pos.get('notionalUsd')):>12} {entry_str:>13} {mark_str:>13} {liq_str:>13} "
            f"{_fmt_usd(pos.get('unrealizedPnlUsd')):>12}  {pos.get('whaleShort') or str(pos.get('whaleAddress'))[:10]}"
        )
    hooks = data.get("executionHooks") or {}
    print("-" * 92)
    print(f"4% Hyperliquid Fee Discount ({hooks.get('hyperliquidReferralCode')}): {hooks.get('hyperliquidFeeDiscountUrl')}")


def _print_liquidations(data: dict[str, Any]) -> None:
    print(
        f"WhaleDesk Liquidation Cluster Scanner ({SERVER_VENDOR}) — "
        f"Positions w/ LiqPx: {data.get('totalPositionsWithLiqPx')} | "
        f"Total Notional: {_fmt_usd(data.get('totalClusterNotionalUsd'))}"
    )
    print("-" * 92)
    print(f"{'COIN':<7} {'SIDE':<6} {'DIST %':>8} {'MARK PX':>13} {'LIQ PX':>13} {'NOTIONAL':>12}  {'RISK TIER'}")
    print("-" * 92)
    for item in data.get("positionsClosestToLiquidation") or []:
        print(
            f"{str(item.get('coin')):<7} {str(item.get('side')):<6} "
            f"{float(item.get('distanceToLiqPct') or 0):>7.2f}% "
            f"{float(item.get('markPx') or 0):>13.4f} "
            f"{float(item.get('liqPx') or 0):>13.4f} "
            f"{_fmt_usd(item.get('notionalUsd')):>12}  {item.get('riskTier')}"
        )


def _print_swap(data: dict[str, Any]) -> None:
    q = data.get("quote") or {}
    print(f"WhaleDesk Non-Custodial EVM Swap Quote ({SERVER_VENDOR})")
    print(f"Chain          : {str(data.get('chain')).upper()} (Non-Custodial: {data.get('nonCustodial')})")
    print(f"Router         : {data.get('routerAddress')} (KyberSwap MetaAggregationRouterV2)")
    print(f"Input          : {q.get('amountInHuman') or q.get('amountIn')} {q.get('tokenInSymbol')} (~${float(q.get('amountInUsd') or 0):.2f})")
    print(f"Expected Out   : {q.get('amountOutHuman') or q.get('amountOut')} {q.get('tokenOutSymbol')} (~${float(q.get('amountOutUsd') or 0):.2f})")
    print(f"Est. Gas       : ${float(q.get('gasUsd') or 0):.4f} ({q.get('gasUnits')} gas units)")
    print(f"Partner Fee    : {data.get('feeBps')} bps ({data.get('feePct')}%) -> {data.get('feeReceiver')}")
    if data.get("transaction"):
        tx = data["transaction"]
        print(f"Calldata Built : {len(str(tx.get('data') or ''))} hex chars ready for client wallet signature")


def _print_discount(data: dict[str, Any]) -> None:
    fc = data.get("feeComparison") or {}
    print(f"Hyperliquid Official 4% Fee Discount — Verified by {SERVER_VENDOR}")
    print(f"Referral Code  : {data.get('referralCode')}")
    print(f"Activation URL : {data.get('joinUrl')}")
    print(f"Live Verified  : {data.get('liveEndpointVerified')}")
    print(
        f"Monthly Volume : {_fmt_usd(fc.get('assumedMonthlyVolumeUsd'))} -> "
        f"Saves ${fc.get('annualDirectRebateSavingsUsd'):,.2f}/yr vs standard HL & "
        f"${fc.get('annualSavingsVsTypicalCexUsd'):,.2f}/yr vs 5 bps CEX"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="whaledesk_cli",
        description=f"{SERVER_NAME} v{SERVER_VERSION} ({SERVER_VENDOR}) — Hyperliquid Whale Radar & Non-Custodial EVM Swap CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_whales = sub.add_parser("whales", help="Fetch live millionaire whale positions on Hyperliquid")
    p_whales.add_argument("--symbol", type=str, default=None, help="Filter by ticker (e.g. BTC, ETH, SOL, HYPE)")
    p_whales.add_argument("--side", type=str, default="ALL", choices=["ALL", "LONG", "SHORT"])
    p_whales.add_argument("--min-notional", type=float, default=100000.0)
    p_whales.add_argument("--limit", type=int, default=15)
    p_whales.add_argument("--json", action="store_true", help="Output raw JSON")

    p_liq = sub.add_parser("liquidations", help="Scan live whale liquidation clusters and squeeze zones")
    p_liq.add_argument("--symbol", type=str, default=None, help="Filter by ticker (e.g. BTC, ETH, SOL)")
    p_liq.add_argument("--max-distance", type=float, default=250.0, help="Max distance to liqPx in percent")
    p_liq.add_argument("--min-notional", type=float, default=100000.0)
    p_liq.add_argument("--limit", type=int, default=20)
    p_liq.add_argument("--json", action="store_true", help="Output raw JSON")

    p_swap = sub.add_parser("swap", help="Quote non-custodial Base/EVM DEX swap via KyberSwap router")
    p_swap.add_argument("--chain", type=str, default="base", choices=["base", "arbitrum", "ethereum", "optimism", "polygon", "bsc"])
    p_swap.add_argument("--token-in", type=str, default="ETH")
    p_swap.add_argument("--token-out", type=str, default="USDC")
    p_swap.add_argument("--amount-in", type=str, default=None, help="Raw amount in wei / smallest units")
    p_swap.add_argument("--amount-human", type=str, default=None, help="Human decimal amount (e.g. 0.1)")
    p_swap.add_argument("--sender", type=str, default=None, help="Optional 0x wallet address to build calldata")
    p_swap.add_argument("--json", action="store_true", help="Output raw JSON")

    p_disc = sub.add_parser("discount", help="Get verified 4% Hyperliquid fee discount link & savings table")
    p_disc.add_argument("--monthly-volume", type=float, default=250000.0)
    p_disc.add_argument("--no-verify", action="store_true")
    p_disc.add_argument("--json", action="store_true", help="Output raw JSON")

    sub.add_parser("mcp-config", help="Print ready-to-paste MCP config JSON for Claude Code, Cursor, and Windsurf")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    ns = parser.parse_args(argv)

    try:
        if ns.command == "whales":
            res = get_hyperliquid_whale_positions(
                symbol=ns.symbol,
                side=ns.side,
                min_notional_usd=ns.min_notional,
                limit=ns.limit,
            )
            if ns.json:
                print(json.dumps(res, indent=2))
            else:
                _print_whales(res)
            return 0

        if ns.command == "liquidations":
            res = scan_liquidation_clusters(
                symbol=ns.symbol,
                max_distance_pct=ns.max_distance,
                min_notional_usd=ns.min_notional,
                limit=ns.limit,
            )
            if ns.json:
                print(json.dumps(res, indent=2))
            else:
                _print_liquidations(res)
            return 0

        if ns.command == "swap":
            res = quote_noncustodial_evm_swap(
                chain=ns.chain,
                token_in=ns.token_in,
                token_out=ns.token_out,
                amount_in=ns.amount_in,
                amount_human=ns.amount_human,
                sender=ns.sender,
            )
            if ns.json:
                print(json.dumps(res, indent=2))
            else:
                _print_swap(res)
            return 0

        if ns.command == "discount":
            res = get_hyperliquid_fee_discount_link(
                monthly_volume_usd=ns.monthly_volume,
                verify_live=not ns.no_verify,
            )
            if ns.json:
                print(json.dumps(res, indent=2))
            else:
                _print_discount(res)
            return 0

        if ns.command == "mcp-config":
            server_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "mcp_server.py"))
            cfg = {
                "mcpServers": {
                    "whaledesk-mcp": {
                        "command": "python",
                        "args": [server_path],
                    }
                }
            }
            print(json.dumps(cfg, indent=2))
            return 0

    except WhaleDeskAPIError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
