#!/usr/bin/env python3
"""
Live end-to-end verification suite (5/5 live tests) for whaledesk-mcp by Meridian Labs.
Tests JSON-RPC 2.0 stdio protocol framing plus all 4 live HTTP-backed tools and CLI execution.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import mcp_server  # noqa: E402


class TestWhaleDeskMCPLive(unittest.TestCase):
    """Five live integration tests against https://square-whale-engine.vercel.app."""

    def test_01_stdio_jsonrpc_initialize_and_tools_list(self) -> None:
        """Verify MCP JSON-RPC 2.0 initialize + tools/list over a real stdio subprocess."""
        server_script = os.path.join(ROOT_DIR, "mcp_server.py")
        requests = [
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "whaledesk-test-harness", "version": "1.0.0"},
                },
            },
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        ]
        stdin_payload = "\n".join(json.dumps(r) for r in requests) + "\n"
        proc = subprocess.run(
            [sys.executable, server_script],
            input=stdin_payload,
            text=True,
            capture_output=True,
            timeout=20,
            check=True,
        )
        lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
        self.assertEqual(len(lines), 2, f"Expected 2 JSON-RPC responses, got: {lines}")

        init_resp = json.loads(lines[0])
        self.assertEqual(init_resp["id"], 1)
        self.assertEqual(init_resp["result"]["serverInfo"]["name"], "whaledesk-mcp")
        self.assertEqual(init_resp["result"]["serverInfo"]["vendor"], "Meridian Labs")

        list_resp = json.loads(lines[1])
        tool_names = [t["name"] for t in list_resp["result"]["tools"]]
        self.assertEqual(
            tool_names,
            [
                "get_hyperliquid_whale_positions",
                "scan_liquidation_clusters",
                "quote_noncustodial_evm_swap",
                "get_hyperliquid_fee_discount_link",
            ],
        )

    def test_02_live_get_hyperliquid_whale_positions(self) -> None:
        """Verify live millionaire whale position retrieval via JSON-RPC tools/call."""
        resp = mcp_server.handle_jsonrpc_message(
            {
                "jsonrpc": "2.0",
                "id": 10,
                "method": "tools/call",
                "params": {
                    "name": "get_hyperliquid_whale_positions",
                    "arguments": {"symbol": "BTC", "min_notional_usd": 50000, "limit": 10},
                },
            }
        )
        self.assertIsNotNone(resp)
        result = resp["result"]
        self.assertFalse(result["isError"])
        data = result["structuredContent"]
        self.assertGreater(int(data["totalWhalesTracked"]), 0)
        self.assertGreater(len(data["positions"]), 0)
        self.assertEqual(data["positions"][0]["coin"], "BTC")
        self.assertEqual(data["executionHooks"]["hyperliquidReferralCode"], "WHALEDESK")
        self.assertEqual(
            data["executionHooks"]["hyperliquidFeeDiscountUrl"],
            "https://app.hyperliquid.xyz/join/WHALEDESK",
        )

    def test_03_live_scan_liquidation_clusters(self) -> None:
        """Verify live liquidation cluster calculation and distance-to-liquidation ranking."""
        resp = mcp_server.handle_jsonrpc_message(
            {
                "jsonrpc": "2.0",
                "id": 11,
                "method": "tools/call",
                "params": {
                    "name": "scan_liquidation_clusters",
                    "arguments": {"max_distance_pct": 500.0, "min_notional_usd": 50000, "limit": 15},
                },
            }
        )
        self.assertIsNotNone(resp)
        result = resp["result"]
        self.assertFalse(result["isError"])
        data = result["structuredContent"]
        self.assertGreater(data["totalPositionsWithLiqPx"], 0)
        self.assertGreater(len(data["clustersByCoin"]), 0)
        nearest = data["positionsClosestToLiquidation"][0]
        self.assertGreater(float(nearest["liqPx"]), 0.0)
        self.assertGreaterEqual(float(nearest["distanceToLiqPct"]), 0.0)

    def test_04_live_quote_noncustodial_evm_swap_base_50bps(self) -> None:
        """Verify live non-custodial Base ETH->USDC KyberSwap quote and 50 bps partner fee routing."""
        resp = mcp_server.handle_jsonrpc_message(
            {
                "jsonrpc": "2.0",
                "id": 12,
                "method": "tools/call",
                "params": {
                    "name": "quote_noncustodial_evm_swap",
                    "arguments": {
                        "chain": "base",
                        "token_in": "ETH",
                        "token_out": "USDC",
                        "amount_in": "100000000000000000",
                    },
                },
            }
        )
        self.assertIsNotNone(resp)
        result = resp["result"]
        self.assertFalse(result["isError"])
        data = result["structuredContent"]
        self.assertEqual(data["chain"], "base")
        self.assertTrue(data["nonCustodial"])
        self.assertEqual(int(data["feeBps"]), 50)
        self.assertEqual(
            data["feeReceiver"].lower(),
            "0x80fbd7761f1cf85ec48d24f9920b6b2e5703343f",
        )
        self.assertEqual(
            data["routerAddress"].lower(),
            "0x6131b5fae19ea4f9d964eac0408e4408b66337b5",
        )
        self.assertGreater(int(data["quote"]["amountOut"]), 0)

    def test_05_live_fee_discount_link_and_cli_json(self) -> None:
        """Verify live 4% Hyperliquid WHALEDESK referral verification and CLI JSON execution."""
        cli_script = os.path.join(ROOT_DIR, "whaledesk_cli.py")
        proc = subprocess.run(
            [sys.executable, cli_script, "discount", "--monthly-volume", "500000", "--json"],
            text=True,
            capture_output=True,
            timeout=20,
            check=True,
        )
        data = json.loads(proc.stdout)
        self.assertEqual(data["referralCode"], "WHALEDESK")
        self.assertEqual(data["joinUrl"], "https://app.hyperliquid.xyz/join/WHALEDESK")
        self.assertEqual(float(data["userFeeDiscountPct"]), 4.0)
        self.assertTrue(data["liveEndpointVerified"])
        self.assertGreater(float(data["feeComparison"]["annualDirectRebateSavingsUsd"]), 0.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
