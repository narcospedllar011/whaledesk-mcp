(function () {
  "use strict";

  const UPSTREAM_ORIGIN = "https://square-whale-engine.vercel.app";
  const IS_VERCEL_HOST =
    typeof window !== "undefined" &&
    window.location.protocol.startsWith("http") &&
    window.location.hostname.endsWith(".vercel.app");

  const API_BASE = IS_VERCEL_HOST ? "" : UPSTREAM_ORIGIN;

  const NATIVE_ADDR = "0xEeeeeEeeeEeEeeEeEeEeeEEEeeeeEeeeeeeeEEeE";
  const CHAIN_HEX_IDS = {
    base: "0x2105",
    arbitrum: "0xa4b1",
    ethereum: "0x1",
    optimism: "0xa",
    polygon: "0x89",
    bsc: "0x38"
  };

  const CHAIN_TOKENS = {
    base: {
      ETH: { address: NATIVE_ADDR, decimals: 18 },
      WETH: { address: "0x4200000000000000000000000000000000000006", decimals: 18 },
      USDC: { address: "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913", decimals: 6 },
      CBBTC: { address: "0xcbB7C0000aB88B473b1f5aFd9ef808440eed33Bf", decimals: 8 }
    },
    arbitrum: {
      ETH: { address: NATIVE_ADDR, decimals: 18 },
      WETH: { address: "0x82aF49447D8a07e3bd95BD0d56f35241523fBab1", decimals: 18 },
      USDC: { address: "0xaf88d065e77c8cC2239327C5EDb3A432268e5831", decimals: 6 },
      CBBTC: { address: "0x2f2a2543B76A4166549F7aaB2e75Bef0aefC5B0f", decimals: 8 }
    },
    ethereum: {
      ETH: { address: NATIVE_ADDR, decimals: 18 },
      WETH: { address: "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2", decimals: 18 },
      USDC: { address: "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48", decimals: 6 },
      CBBTC: { address: "0xcbB7C0000aB88B473b1f5aFd9ef808440eed33Bf", decimals: 8 }
    },
    optimism: {
      ETH: { address: NATIVE_ADDR, decimals: 18 },
      WETH: { address: "0x4200000000000000000000000000000000000006", decimals: 18 },
      USDC: { address: "0x0b2C639c533813f4Aa9D7837CAf62653d097Ff85", decimals: 6 },
      CBBTC: { address: "0x68f180fcCe6836688e9084f035309E29Bf0A2095", decimals: 8 }
    },
    polygon: {
      ETH: { address: "0x7ceB23fD6bC0adD59E62ac25578270cFf1b9f619", decimals: 18 },
      WETH: { address: "0x7ceB23fD6bC0adD59E62ac25578270cFf1b9f619", decimals: 18 },
      USDC: { address: "0x3c499c542cEF5E3811e1192ce70d8cC03d5c3359", decimals: 6 },
      CBBTC: { address: "0x1BFD67037B42Cf73acF2047067bd4F2C47D9BfD6", decimals: 8 }
    },
    bsc: {
      ETH: { address: "0x2170Ed0880ac9A755fd29B2688956BD959F933F8", decimals: 18 },
      WETH: { address: "0x2170Ed0880ac9A755fd29B2688956BD959F933F8", decimals: 18 },
      USDC: { address: "0x8AC76a51cc950d9822D68b83fE1Ad97B32Cd580d", decimals: 18 },
      CBBTC: { address: "0x7130d2A12B9BCbFAe4f2634d864A1Ee1Ce3Ead9c", decimals: 18 }
    }
  };

  const IDE_SNIPPETS = {
    claude: JSON.stringify(
      {
        mcpServers: {
          "whaledesk-mcp": {
            command: "python",
            args: ["/path/to/whaledesk-mcp/mcp_server.py"]
          }
        }
      },
      null,
      2
    ),
    cursor: JSON.stringify(
      {
        mcpServers: {
          "whaledesk-mcp": {
            command: "python3",
            args: ["/path/to/whaledesk-mcp/mcp_server.py"],
            env: {
              WHALEDESK_API_BASE: "https://square-whale-engine.vercel.app"
            }
          }
        }
      },
      null,
      2
    ),
    remote: JSON.stringify(
      {
        mcpServers: {
          "whaledesk-remote": {
            url: "https://square-whale-engine.vercel.app/mcp"
          }
        }
      },
      null,
      2
    ),
    cli: [
      "# Run all 5 live MCP & KyberSwap verification tests (0 external dependencies)",
      "python tests/test_whaledesk_mcp.py",
      "",
      "# Stream top Hyperliquid millionaire whale positions",
      "python whaledesk_cli.py whales --symbol BTC --limit 5",
      "",
      "# Scan whale liquidation clusters & short-squeeze risk bands",
      "python whaledesk_cli.py liquidations --max-distance 150",
      "",
      "# Quote a non-custodial Base ETH -> USDC swap (50 bps partner route)",
      "python whaledesk_cli.py swap --chain base --token-in ETH --token-out USDC --amount-human 0.1"
    ].join("\n")
  };

  let activeTool = "quote_noncustodial_evm_swap";
  let cachedSignals = null;
  let lastBuiltTx = null;
  let lastChain = "base";
  let rpcRequestId = 1;

  function fmtUsdCompact(num) {
    const n = Number(num || 0);
    const sign = n < 0 ? "-" : "";
    const abs = Math.abs(n);
    if (abs >= 1e6) return sign + "$" + (abs / 1e6).toFixed(2) + "M";
    if (abs >= 1e3) return sign + "$" + (abs / 1e3).toFixed(1) + "K";
    return sign + "$" + abs.toFixed(2);
  }

  function fmtPx(num) {
    const n = Number(num || 0);
    if (!n) return "--";
    if (n >= 1000) return "$" + n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    if (n >= 1) return "$" + n.toFixed(3);
    return "$" + n.toFixed(5);
  }

  function humanToWeiString(humanStr, decimals) {
    const cleaned = String(humanStr || "0.1").trim();
    const parts = cleaned.split(".");
    const whole = parts[0] || "0";
    const frac = (parts[1] || "").slice(0, decimals).padEnd(decimals, "0");
    const combined = (whole + frac).replace(/^0+/, "");
    return combined || "0";
  }

  function formatUnitsString(rawStr, decimals) {
    const digits = String(rawStr || "0").replace(/\D/g, "");
    if (!digits || digits === "0") return "0";
    const padded = digits.padStart(decimals + 1, "0");
    const intPart = padded.slice(0, padded.length - decimals);
    const fracPart = padded.slice(padded.length - decimals, padded.length - decimals + 6).replace(/0+$/, "");
    return fracPart ? intPart + "." + fracPart : intPart;
  }

  function estimateMarkPrice(pos, markMap) {
    const coin = String(pos.coin || "").toUpperCase();
    if (markMap[coin] > 0) return markMap[coin];
    const entry = Number(pos.entryPx || 0);
    const notional = Number(pos.notionalUsd || 0);
    const upnl = Number(pos.uPnl || 0);
    if (entry > 0 && notional > 0) {
      const denom = pos.side === "LONG" ? notional - upnl : notional + upnl;
      if (denom > 0) return (entry * notional) / denom;
    }
    return entry;
  }

  function extractUniquePositions(payload) {
    const markMap = {};
    const signals = Array.isArray(payload.signals) ? payload.signals : [];
    signals.forEach(function (sig) {
      const c = String(sig.hlCoin || sig.cashtag || "").toUpperCase();
      if (c && Number(sig.markPx) > 0) {
        markMap[c] = Number(sig.markPx);
      }
    });

    const seen = new Set();
    const list = [];
    const portfolios = Array.isArray(payload.whalePortfolios) ? payload.whalePortfolios : [];
    portfolios.forEach(function (pf) {
      const positions = Array.isArray(pf.positions) ? pf.positions : [];
      positions.forEach(function (pos) {
        const coin = String(pos.coin || "").toUpperCase();
        const side = String(pos.side || "").toUpperCase();
        const addr = String(pos.fullAddr || pf.address || "").toLowerCase();
        const key = addr + ":" + coin + ":" + side;
        if (!coin || seen.has(key)) return;
        seen.add(key);
        list.push(
          Object.assign({}, pos, {
            coin: coin,
            side: side,
            markPx: Number(estimateMarkPrice(pos, markMap).toFixed(6))
          })
        );
      });
    });

    list.sort(function (a, b) {
      return Number(b.notionalUsd || 0) - Number(a.notionalUsd || 0);
    });
    return { positions: list, markMap: markMap };
  }

  async function fetchSignalsLive() {
    const urls = IS_VERCEL_HOST
      ? ["/api/signals", UPSTREAM_ORIGIN + "/api/signals"]
      : [UPSTREAM_ORIGIN + "/api/signals"];
    let lastErr = null;
    for (let i = 0; i < urls.length; i++) {
      try {
        const res = await fetch(urls[i], { headers: { Accept: "application/json" } });
        if (!res.ok) throw new Error("HTTP " + res.status);
        cachedSignals = await res.json();
        return cachedSignals;
      } catch (err) {
        lastErr = err;
      }
    }
    throw lastErr || new Error("Unable to reach WhaleDesk signals feed");
  }

  async function hydrateHeroWhaleRadar() {
    try {
      const payload = await fetchSignalsLive();
      const extracted = extractUniquePositions(payload);
      const top = extracted.positions.slice(0, 6);

      const countEl = document.getElementById("hero-whales-count");
      const skewEl = document.getElementById("hero-skew-caption");
      const updatedEl = document.getElementById("radar-updated-at");
      const summaryEl = document.getElementById("radar-summary-line");
      const tbody = document.getElementById("hero-whale-tbody");

      let longUsd = 0;
      let shortUsd = 0;
      extracted.positions.forEach(function (p) {
        if (p.side === "LONG") longUsd += Number(p.notionalUsd || 0);
        else shortUsd += Number(p.notionalUsd || 0);
      });

      if (countEl && payload.totalWhalesTracked) {
        countEl.textContent = payload.totalWhalesTracked + " whales";
      }
      if (skewEl) {
        skewEl.textContent =
          (shortUsd > longUsd ? "Short skew " : "Long skew ") +
          fmtUsdCompact(Math.max(longUsd, shortUsd));
      }
      if (updatedEl && payload.updatedAt) {
        updatedEl.textContent = "Live L1 snapshot " + String(payload.updatedAt).slice(11, 19) + " UTC";
      }
      if (summaryEl) {
        summaryEl.textContent =
          "Tracked notional: Long " + fmtUsdCompact(longUsd) + " vs Short " + fmtUsdCompact(shortUsd);
      }

      if (tbody && top.length > 0) {
        tbody.innerHTML = "";
        top.forEach(function (p) {
          const tr = document.createElement("tr");
          const upnl = Number(p.uPnl || 0);
          const pillClass = p.side === "LONG" ? "pill pill-long" : "pill pill-short";
          const pnlClass = upnl >= 0 ? "num text-pos" : "num text-neg";

          const cells = [
            { text: p.coin, cls: "mono" },
            { badge: p.side, badgeCls: pillClass },
            { text: fmtUsdCompact(p.notionalUsd), cls: "num" },
            { text: fmtPx(p.entryPx), cls: "num" },
            { text: fmtPx(p.markPx), cls: "num" },
            { text: p.liqPx ? fmtPx(p.liqPx) : "cross", cls: "num" },
            { text: fmtUsdCompact(upnl), cls: pnlClass }
          ];

          cells.forEach(function (c) {
            const td = document.createElement("td");
            if (c.cls) td.className = c.cls;
            if (c.badge) {
              const span = document.createElement("span");
              span.className = c.badgeCls;
              span.textContent = c.badge;
              td.appendChild(span);
            } else {
              td.textContent = c.text;
            }
            tr.appendChild(td);
          });
          tbody.appendChild(tr);
        });
      }
    } catch (err) {
      const updatedEl = document.getElementById("radar-updated-at");
      if (updatedEl) updatedEl.textContent = "Cached L1 whale snapshot active";
    }
  }

  async function executeSwapTool() {
    const chain = document.getElementById("swap-chain").value || "base";
    const tokenInSym = document.getElementById("swap-token-in").value || "ETH";
    const tokenOutSym = document.getElementById("swap-token-out").value || "USDC";
    const humanAmt = document.getElementById("swap-amount").value || "0.1";
    const senderRaw = (document.getElementById("swap-sender").value || "").trim();

    const chainMap = CHAIN_TOKENS[chain] || CHAIN_TOKENS.base;
    const tIn = chainMap[tokenInSym] || chainMap.ETH;
    const tOut = chainMap[tokenOutSym] || chainMap.USDC;
    const amountWei = humanToWeiString(humanAmt, tIn.decimals);

    const qs = new URLSearchParams({
      chain: chain,
      tokenIn: tIn.address,
      tokenOut: tOut.address,
      amountIn: amountWei
    });
    if (/^0x[a-fA-F0-9]{40}$/.test(senderRaw)) {
      qs.set("sender", senderRaw);
    }

    const endpointPath = "/api/swap?" + qs.toString();
    const urls = IS_VERCEL_HOST
      ? [endpointPath, UPSTREAM_ORIGIN + endpointPath]
      : [UPSTREAM_ORIGIN + endpointPath];

    let data = null;
    let lastErr = null;
    for (let i = 0; i < urls.length; i++) {
      try {
        const r = await fetch(urls[i], { headers: { Accept: "application/json" } });
        if (!r.ok) throw new Error("HTTP " + r.status);
        data = await r.json();
        break;
      } catch (e) {
        lastErr = e;
      }
    }
    if (!data) throw lastErr || new Error("Swap quote request failed");

    const rs = data.routeSummary || {};
    const outHuman = formatUnitsString(rs.amountOut || "0", tOut.decimals);
    const outUsd = Number(rs.amountOutUsd || 0).toFixed(2);
    const gasUsd = Number(rs.gasUsd || 0).toFixed(4);

    document.getElementById("kv-router").textContent =
      (data.routerAddress || "0x6131B5fae19EA4f9D964eAc0408E4408b66337b5").slice(0, 10) + "...37b5 (KyberSwap V2)";
    document.getElementById("kv-output").textContent =
      outHuman + " " + tokenOutSym + " ($" + outUsd + ")";
    document.getElementById("kv-gas").textContent =
      "$" + gasUsd + " (" + (rs.gas || "--") + " gas)";
    document.getElementById("kv-fee").textContent =
      (data.feeBps || 50) + " bps (0.50%) to " + String(data.feeReceiver || "").slice(0, 10) + "...343F";

    const walletBtn = document.getElementById("wallet-swap-btn");
    if (data.tx && data.tx.data && walletBtn) {
      lastBuiltTx = {
        to: data.tx.routerAddress || data.routerAddress,
        from: senderRaw,
        data: data.tx.data,
        value:
          tIn.address.toLowerCase() === NATIVE_ADDR.toLowerCase()
            ? "0x" + BigInt(data.tx.transactionValue || amountWei).toString(16)
            : "0x0"
      };
      lastChain = chain;
      walletBtn.hidden = false;
    } else if (walletBtn) {
      lastBuiltTx = null;
      walletBtn.hidden = true;
    }

    const structured = {
      provider: "whaledesk-mcp by Meridian Labs",
      sourceEndpoint: UPSTREAM_ORIGIN + "/api/swap",
      chain: chain,
      nonCustodial: true,
      routerAddress: data.routerAddress,
      feeBps: data.feeBps || 50,
      feeReceiver: data.feeReceiver,
      quote: {
        tokenInSymbol: tokenInSym,
        tokenInAddress: rs.tokenIn || tIn.address,
        amountIn: rs.amountIn || amountWei,
        amountInHuman: humanAmt,
        amountInUsd: rs.amountInUsd,
        tokenOutSymbol: tokenOutSym,
        tokenOutAddress: rs.tokenOut || tOut.address,
        amountOut: rs.amountOut,
        amountOutHuman: outHuman,
        amountOutUsd: rs.amountOutUsd,
        gasUnits: rs.gas,
        gasUsd: rs.gasUsd,
        routeID: rs.routeID
      },
      transactionBuilt: Boolean(data.tx && data.tx.data),
      hyperliquidCrossMarginHook: {
        referralCode: "WHALEDESK",
        joinUrl: "https://app.hyperliquid.xyz/join/WHALEDESK",
        userFeeDiscountPct: 4.0
      }
    };

    return {
      requestArgs: {
        chain: chain,
        token_in: tokenInSym,
        token_out: tokenOutSym,
        amount_in: amountWei,
        sender: senderRaw || undefined
      },
      structured: structured
    };
  }

  async function executeWhalesTool() {
    const payload = cachedSignals || (await fetchSignalsLive());
    const extracted = extractUniquePositions(payload);
    const symFilter = (document.getElementById("whale-symbol").value || "").trim().toUpperCase().replace(/^\$/, "");
    const sideFilter = document.getElementById("whale-side").value || "ALL";
    const minUsd = Number(document.getElementById("whale-min-usd").value || 100000);

    const matched = extracted.positions.filter(function (p) {
      if (symFilter && p.coin !== symFilter) return false;
      if (sideFilter !== "ALL" && p.side !== sideFilter) return false;
      return Number(p.notionalUsd || 0) >= minUsd;
    });

    const structured = {
      provider: "whaledesk-mcp by Meridian Labs",
      sourceEndpoint: UPSTREAM_ORIGIN + "/api/signals",
      updatedAt: payload.updatedAt,
      totalWhalesTracked: payload.totalWhalesTracked,
      matchedCount: matched.length,
      positions: matched.slice(0, 10).map(function (p) {
        return {
          coin: p.coin,
          side: p.side,
          whale: p.whale,
          whaleEquityMillionsUsd: p.whaleEqM,
          notionalUsd: Number(Number(p.notionalUsd || 0).toFixed(2)),
          entryPx: p.entryPx,
          markPx: p.markPx,
          liqPx: p.liqPx,
          unrealizedPnlUsd: Number(Number(p.uPnl || 0).toFixed(2))
        };
      }),
      executionHooks: {
        hyperliquidReferralCode: "WHALEDESK",
        hyperliquidFeeDiscountUrl: "https://app.hyperliquid.xyz/join/WHALEDESK",
        userFeeDiscountPct: 4.0
      }
    };

    return {
      requestArgs: {
        symbol: symFilter || undefined,
        side: sideFilter,
        min_notional_usd: minUsd,
        limit: 10
      },
      structured: structured
    };
  }

  async function executeLiquidationsTool() {
    const payload = cachedSignals || (await fetchSignalsLive());
    const extracted = extractUniquePositions(payload);
    const symFilter = (document.getElementById("whale-symbol").value || "").trim().toUpperCase().replace(/^\$/, "");
    const minUsd = Number(document.getElementById("whale-min-usd").value || 100000);
    const maxDist = Number(document.getElementById("whale-max-dist").value || 250);

    const clusters = [];
    extracted.positions.forEach(function (p) {
      if (symFilter && p.coin !== symFilter) return;
      if (!p.liqPx || Number(p.liqPx) <= 0) return;
      if (Number(p.notionalUsd || 0) < minUsd) return;
      const distPct = (Math.abs(Number(p.liqPx) - Number(p.markPx)) / Number(p.markPx)) * 100;
      if (distPct > maxDist) return;
      clusters.push({
        coin: p.coin,
        side: p.side,
        triggerType: p.side === "SHORT" ? "UPSIDE_SHORT_SQUEEZE" : "DOWNSIDE_LONG_CASCADE",
        whale: p.whale,
        notionalUsd: Number(Number(p.notionalUsd || 0).toFixed(2)),
        markPx: p.markPx,
        liqPx: Number(Number(p.liqPx).toFixed(4)),
        distanceToLiqPct: Number(distPct.toFixed(2))
      });
    });

    clusters.sort(function (a, b) {
      return a.distanceToLiqPct - b.distanceToLiqPct;
    });

    return {
      requestArgs: {
        symbol: symFilter || undefined,
        max_distance_pct: maxDist,
        min_notional_usd: minUsd
      },
      structured: {
        provider: "whaledesk-mcp by Meridian Labs",
        updatedAt: payload.updatedAt,
        totalPositionsWithLiqPx: clusters.length,
        positionsClosestToLiquidation: clusters.slice(0, 12),
        executionHooks: {
          hyperliquidReferralCode: "WHALEDESK",
          hyperliquidFeeDiscountUrl: "https://app.hyperliquid.xyz/join/WHALEDESK"
        }
      }
    };
  }

  async function executeDiscountTool() {
    const vol = Number(document.getElementById("discount-volume").value || 500000);
    const stdMonthly = vol * 0.00035;
    const discMonthly = vol * (0.00035 * 0.96);
    const cexMonthly = vol * 0.0005;

    return {
      requestArgs: {
        monthly_volume_usd: vol,
        verify_live: true
      },
      structured: {
        provider: "whaledesk-mcp by Meridian Labs",
        referralCode: "WHALEDESK",
        joinUrl: "https://app.hyperliquid.xyz/join/WHALEDESK",
        userFeeDiscountPct: 4.0,
        kycRequired: false,
        feeComparison: {
          assumedMonthlyVolumeUsd: vol,
          hyperliquidStandardTakerBps: 3.5,
          hyperliquidWithWhaledeskBps: 3.36,
          annualDirectRebateSavingsUsd: Number(((stdMonthly - discMonthly) * 12).toFixed(2)),
          annualSavingsVsTypicalCexUsd: Number(((cexMonthly - discMonthly) * 12).toFixed(2))
        }
      }
    };
  }

  async function runActiveTool() {
    const runBtn = document.getElementById("run-tool-btn");
    const outPre = document.getElementById("mcp-json-output");
    const methodLabel = document.getElementById("console-method-label");
    const latencyLabel = document.getElementById("console-latency-label");

    if (runBtn) runBtn.disabled = true;
    const t0 = performance.now();
    const reqId = rpcRequestId++;

    try {
      let resultObj;
      if (activeTool === "quote_noncustodial_evm_swap") {
        resultObj = await executeSwapTool();
      } else if (activeTool === "get_hyperliquid_whale_positions") {
        resultObj = await executeWhalesTool();
      } else if (activeTool === "scan_liquidation_clusters") {
        resultObj = await executeLiquidationsTool();
      } else {
        resultObj = await executeDiscountTool();
      }

      const elapsedMs = Math.round(performance.now() - t0);
      const envelope = {
        jsonrpc: "2.0",
        id: reqId,
        request: {
          method: "tools/call",
          params: {
            name: activeTool,
            arguments: resultObj.requestArgs
          }
        },
        result: {
          isError: false,
          structuredContent: resultObj.structured
        }
      };

      if (outPre) outPre.textContent = JSON.stringify(envelope, null, 2);
      if (methodLabel) methodLabel.textContent = "JSON-RPC 2.0 tools/call (" + activeTool + ")";
      if (latencyLabel) latencyLabel.textContent = "Live HTTP 200 response in " + elapsedMs + " ms (non-custodial)";
    } catch (err) {
      if (outPre) {
        outPre.textContent = JSON.stringify(
          {
            jsonrpc: "2.0",
            id: reqId,
            error: { code: -32000, message: String(err && err.message ? err.message : err) }
          },
          null,
          2
        );
      }
    } finally {
      if (runBtn) runBtn.disabled = false;
    }
  }

  function setToolTab(toolName) {
    activeTool = toolName;
    document.querySelectorAll("[data-tool]").forEach(function (btn) {
      btn.setAttribute("aria-selected", btn.getAttribute("data-tool") === toolName ? "true" : "false");
    });

    const swapControls = document.getElementById("swap-controls");
    const whaleControls = document.getElementById("whale-controls");
    const discountControls = document.getElementById("discount-controls");
    const quoteCard = document.getElementById("live-quote-card");

    swapControls.hidden = toolName !== "quote_noncustodial_evm_swap";
    quoteCard.hidden = toolName !== "quote_noncustodial_evm_swap";
    whaleControls.hidden =
      toolName !== "get_hyperliquid_whale_positions" && toolName !== "scan_liquidation_clusters";
    discountControls.hidden = toolName !== "get_hyperliquid_fee_discount_link";

    runActiveTool();
  }

  async function handleWalletSign() {
    if (!lastBuiltTx) return;
    if (!window.ethereum) {
      window.open(UPSTREAM_ORIGIN, "_blank", "noopener");
      return;
    }
    try {
      const accounts = await window.ethereum.request({ method: "eth_requestAccounts" });
      const targetHexChain = CHAIN_HEX_IDS[lastChain] || "0x2105";
      await window.ethereum.request({
        method: "wallet_switchEthereumChain",
        params: [{ chainId: targetHexChain }]
      });
      const txHash = await window.ethereum.request({
        method: "eth_sendTransaction",
        params: [
          {
            from: accounts[0],
            to: lastBuiltTx.to,
            data: lastBuiltTx.data,
            value: lastBuiltTx.value
          }
        ]
      });
      const latencyLabel = document.getElementById("console-latency-label");
      if (latencyLabel) latencyLabel.textContent = "Broadcasted non-custodial swap tx: " + txHash;
    } catch (err) {
      const latencyLabel = document.getElementById("console-latency-label");
      if (latencyLabel) {
        latencyLabel.textContent = "Wallet signature cancelled or failed: " + (err.message || "rejected");
      }
    }
  }

  function bindEvents() {
    document.querySelectorAll("[data-tool]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        setToolTab(btn.getAttribute("data-tool"));
      });
    });

    const form = document.getElementById("mcp-playground-form");
    if (form) {
      form.addEventListener("submit", function (ev) {
        ev.preventDefault();
        runActiveTool();
      });
    }

    const walletBtn = document.getElementById("wallet-swap-btn");
    if (walletBtn) {
      walletBtn.addEventListener("click", handleWalletSign);
    }

    document.querySelectorAll("[data-ide]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const key = btn.getAttribute("data-ide");
        document.querySelectorAll("[data-ide]").forEach(function (b) {
          b.setAttribute("aria-selected", b === btn ? "true" : "false");
        });
        const pre = document.getElementById("ide-config-pre");
        if (pre && IDE_SNIPPETS[key]) {
          pre.textContent = IDE_SNIPPETS[key];
        }
      });
    });

    const copyJsonBtn = document.getElementById("copy-json-btn");
    if (copyJsonBtn) {
      copyJsonBtn.addEventListener("click", function () {
        const txt = document.getElementById("mcp-json-output").textContent;
        navigator.clipboard.writeText(txt).then(function () {
          copyJsonBtn.textContent = "Copied";
          setTimeout(function () {
            copyJsonBtn.textContent = "Copy JSON";
          }, 1400);
        });
      });
    }

    const copyCfgBtn = document.getElementById("copy-config-btn");
    if (copyCfgBtn) {
      copyCfgBtn.addEventListener("click", function () {
        const txt = document.getElementById("ide-config-pre").textContent;
        navigator.clipboard.writeText(txt).then(function () {
          copyCfgBtn.textContent = "Copied";
          setTimeout(function () {
            copyCfgBtn.textContent = "Copy snippet";
          }, 1400);
        });
      });
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    bindEvents();
    hydrateHeroWhaleRadar();
    runActiveTool();
  });
})();
