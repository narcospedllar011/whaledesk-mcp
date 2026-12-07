# whaledesk-mcp

**Open-Source Hyperliquid Whale Radar & Non-Custodial Base/EVM Swap Model Context Protocol (MCP) Server + CLI**

Built by **Meridian Labs** | Zero External Dependencies (Python 3.11+ Standard Library Only) | MIT License

- **Live Interactive MCP Playground:** [https://whaledesk-mcp.vercel.app/](https://whaledesk-mcp.vercel.app/)
- **Protocol & JSON-RPC 2.0 Specification:** [https://whaledesk-mcp.vercel.app/docs.html](https://whaledesk-mcp.vercel.app/docs.html)
- **LLM & Agent Discovery Manifest (`llms.txt`):** [https://whaledesk-mcp.vercel.app/llms.txt](https://whaledesk-mcp.vercel.app/llms.txt)
- **Upstream Live Whale Terminal:** [https://square-whale-engine.vercel.app/](https://square-whale-engine.vercel.app/)
- **Hyperliquid 4% Lifetime Fee Rebate (`WHALEDESK`):** [https://app.hyperliquid.xyz/join/WHALEDESK](https://app.hyperliquid.xyz/join/WHALEDESK)

---

## Live Interactive Playground Preview

![WhaleDesk MCP Live Hyperliquid Millionaire Whale Radar](https://whaledesk-mcp.vercel.app/screenshots/whaledesk-mcp-whale-radar.png)

![WhaleDesk MCP Non-Custodial Base Swap & JSON-RPC 2.0 Console](https://whaledesk-mcp.vercel.app/screenshots/whaledesk-mcp-base-swap-playground.png)

---

## Why `whaledesk-mcp`?

`whaledesk-mcp` connects **Claude Code**, **Claude Desktop**, **Cursor**, **Windsurf**, and autonomous Python trading agents to live on-chain Hyperliquid L1 millionaire whale positions and non-custodial EVM DEX swap routing across **Base**, **Arbitrum**, **Ethereum**, **Optimism**, **Polygon**, and **BSC** — using **zero third-party `pip` packages** and **zero API keys**.

### 4 Live Production MCP Tools

| Tool Name | Upstream Live Endpoint | Capabilities |
| :--- | :--- | :--- |
| `get_hyperliquid_whale_positions` | `GET /api/signals` | Streams live `$100K–$100M+` millionaire perpetual positions on Hyperliquid L1 with entry price, mark price, liquidation threshold, unrealized PnL, directional long/short skew, and bid/ask orderbook walls. |
| `scan_liquidation_clusters` | `GET /api/signals` | Computes exact percentage distance from live mark price to every tracked whale `liqPx` and ranks upside short-squeeze and downside long-cascade notional clusters. |
| `quote_noncustodial_evm_swap` | `GET /api/swap` | Fetches live multi-hop DEX quotes and optional client-signable calldata across Base, Arbitrum, Ethereum, Optimism, Polygon, and BSC via official KyberSwap `MetaAggregationRouterV2` (`0x6131B5fae19EA4f9D964eAc0408E4408b66337b5`). |
| `get_hyperliquid_fee_discount_link` | `GET /mcp` | Verifies and returns the official Hyperliquid L1 **4% lifetime trading fee discount** link (`https://app.hyperliquid.xyz/join/WHALEDESK`, code `WHALEDESK`, zero KYC) plus annualized taker fee savings. |

---

## Quickstart for AI Coding Assistants

Because `mcp_server.py` uses only the Python 3.11+ standard library, no virtual environment or `pip install` step is required.

### Claude Code / Claude Desktop (`claude_desktop_config.json` or `.mcp.json`)

```json
{
  "mcpServers": {
    "whaledesk-mcp": {
      "command": "python",
      "args": ["/absolute/path/to/whaledesk-mcp/mcp_server.py"]
    }
  }
}
```

### Cursor / Windsurf (`~/.cursor/mcp.json` or `~/.codeium/windsurf/mcp_config.json`)

```json
{
  "mcpServers": {
    "whaledesk-mcp": {
      "command": "python3",
      "args": ["/absolute/path/to/whaledesk-mcp/mcp_server.py"],
      "env": {
        "WHALEDESK_API_BASE": "https://square-whale-engine.vercel.app"
      }
    }
  }
}
```

### Zero-Install Remote HTTP MCP Endpoint

If your agent runtime supports remote HTTP JSON-RPC 2.0 MCP servers directly:

```json
{
  "mcpServers": {
    "whaledesk-remote": {
      "url": "https://square-whale-engine.vercel.app/mcp"
    }
  }
}
```

---

## Command-Line Interface (`whaledesk_cli.py`)

```bash
# 1. Stream top live Hyperliquid millionaire whale positions
python whaledesk_cli.py whales --symbol BTC --limit 5

# 2. Scan nearest whale liquidation clusters and squeeze risk tiers
python whaledesk_cli.py liquidations --max-distance 150

# 3. Quote a non-custodial Base 0.1 ETH -> USDC swap
python whaledesk_cli.py swap --chain base --token-in ETH --token-out USDC --amount-human 0.1

# 4. Build non-custodial client-signable calldata for an EVM wallet
python whaledesk_cli.py swap --chain base --token-in ETH --token-out USDC --amount-human 0.1 \
  --sender 0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96045 --json

# 5. Verify 4% Hyperliquid fee rebate savings for $500k/mo perp volume
python whaledesk_cli.py discount --monthly-volume 500000
```

---

## Live End-to-End Verification (`5/5` Live Tests)

Run the included `unittest` suite against the live production HTTPS endpoints:

```bash
python tests/test_whaledesk_mcp.py
```

Verified checks:
1. `test_01_stdio_jsonrpc_initialize_and_tools_list` — Subprocess stdio JSON-RPC 2.0 `initialize` + `tools/list` handshake (`Meridian Labs`, 4 tools).
2. `test_02_live_get_hyperliquid_whale_positions` — Live Hyperliquid millionaire whale position query and `WHALEDESK` referral verification.
3. `test_03_live_scan_liquidation_clusters` — Live mark-to-liquidation percentage distance math and cluster aggregation.
4. `test_04_live_quote_noncustodial_evm_swap_base_50bps` — Live Base `0.1 ETH -> USDC` KyberSwap route quote verifying `routerAddress` (`0x6131B5fae19EA4f9D964eAc0408E4408b66337b5`), `feeBps` (`50`), and `feeReceiver` (`0x80fBD7761f1CF85Ec48d24f9920b6B2e5703343F`).
5. `test_05_live_fee_discount_link_and_cli_json` — Live `GET /mcp` manifest check + CLI JSON roundtrip for `https://app.hyperliquid.xyz/join/WHALEDESK` (`4.0%` user fee discount).

---

## Non-Custodial Security & Fee Disclosure

- **Zero Private Keys / Zero Custody:** Neither `whaledesk-mcp` nor the upstream WhaleDesk API ever requests, stores, or transmits private keys or seed phrases. When `sender` is supplied to `quote_noncustodial_evm_swap`, unsigned transaction calldata is returned for local wallet inspection and signing.
- **Audited Router Settlement:** Swap quotes target the official KyberSwap `MetaAggregationRouterV2` (`0x6131B5fae19EA4f9D964eAc0408E4408b66337b5`) with output tokens settling directly back to the caller wallet (`50 bps` / `0.50%` partner routing fee to `0x80fBD7761f1CF85Ec48d24f9920b6B2e5703343F`).
- **Hyperliquid L1 Fee Rebate:** Activating referral code [`WHALEDESK`](https://app.hyperliquid.xyz/join/WHALEDESK) grants new or unlinked wallets an immediate **4% lifetime trading fee discount** on Hyperliquid L1 Perpetuals and Spot with zero KYC.

---

## License

MIT License — Copyright (c) 2026 **Meridian Labs**.
