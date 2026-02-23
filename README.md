# Chainlink Oracle Feed Risk Monitor

A production-style risk monitoring tool for **Chainlink price feeds** on Ethereum Mainnet.

Built by **Andrew Ewuola**
Blockchain Intelligence Analyst

---

## Overview

This tool monitors live Chainlink oracle feeds and evaluates operational and structural risk across three core dimensions:

1. **Staleness Risk** – Is the feed updating on time?
2. **Price Deviation Risk** – Are there abnormal price jumps?
3. **Transmitter Concentration Risk** – Is submission power overly centralized?

Each feed is assigned:

* **Risk Score:** 0–100
* **Risk Classification:**

  * 🟢 HEALTHY
  * 🟡 LOW RISK
  * 🟠 MEDIUM RISK
  * 🔴 HIGH RISK

---

## Monitored Feeds

The monitor currently tracks the following Ethereum Mainnet feeds:

* ETH / USD
* BTC / USD
* LINK / USD
* DAI / USD
* USDC / USD

Feeds can be expanded by modifying the configuration in `monitor.py`.

---

## Installation & Usage

### 1️⃣ Install Dependencies

```bash
pip install -r requirements.txt
```

### 2️⃣ Run the Monitor

```bash
python monitor.py
```

No API key required.
The script connects automatically to a free public Ethereum RPC endpoint.

---

## Sample Output

```
🔗 CHAINLINK ORACLE FEED RISK MONITOR
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Monitoring 5 feeds on Ethereum Mainnet

=================================================================
  FEED: ETH/USD
  Risk Score: 0/100  🟢 HEALTHY
=================================================================

  📅 STALENESS CHECK  [✅ Fresh]
     Last Update : 2026-02-23 08:14:22 UTC
     Feed Age    : 4.2 minutes

  📊 DEVIATION CHECK  [✅ Normal]
     Rounds Analyzed    : 10
     Max Deviation      : 0.1823%
     Flagged Deviations : 0

  🔍 TRANSMITTER CONCENTRATION CHECK
     Status             : ✅ Distributed
     Unique Transmitters: 8
     Top Share          : 18.2%
```

---

## Risk Model Configuration

All thresholds are configurable at the top of `monitor.py`.

| Parameter                 | Default     | Description                                                 |
| ------------------------- | ----------- | ----------------------------------------------------------- |
| `STALE_THRESHOLD_SECONDS` | 3600 (1 hr) | Flags feed if last update exceeds this window               |
| `DEVIATION_THRESHOLD_PCT` | 1.0%        | Flags abnormal round-to-round price movement                |
| `CONCENTRATION_THRESHOLD` | 50%         | Flags if a single transmitter exceeds this submission share |
| `ROUNDS_TO_ANALYZE`       | 10          | Number of historical rounds analyzed                        |

This allows tuning for:

* Volatile markets
* Stablecoin feeds
* Research vs. production environments

---

## Why This Matters

Chainlink price feeds are core infrastructure for major DeFi protocols such as:

* Aave
* Compound
* Synthetix

These protocols rely on oracle data for:

* Collateral valuation
* Liquidation triggers
* Borrow limits
* Derivatives settlement

A stale, manipulated, or centralized feed can cascade into:

* Incorrect liquidations
* Undercollateralized positions
* Systemic insolvency

This monitor provides a **first-line risk detection layer** before incidents escalate.

---

## Methodology

### 1️⃣ Staleness Detection

* Pulls `latestRoundData()`
* Compares `updatedAt` against current UTC time
* Flags feeds exceeding the configured heartbeat window

---

### 2️⃣ Deviation Analysis

* Fetches the last **N rounds** via `getRoundData()`
* Computes percentage change between consecutive rounds
* Flags deviations exceeding the configured threshold

Helps detect:

* Flash anomalies
* Oracle submission errors
* Potential manipulation

---

### 3️⃣ Transmitter Concentration Analysis

* Parses `AnswerUpdated` events
* Identifies oracle node submission distribution
* Calculates Herfindahl-style concentration

If one transmitter exceeds the configured dominance threshold, the feed is flagged for **centralization risk**.

---

## Architecture Highlights

* Web3.py smart contract interaction
* On-chain event parsing
* Deterministic risk scoring model
* Human-readable CLI reporting
* Configurable production thresholds

---

## Potential Extensions

* Real-time alerting (Slack / Telegram / Webhook)
* Historical risk logging to database
* Dashboard visualization (Streamlit / Grafana)
* Multi-chain support (Arbitrum, Optimism, Base)
* Automated anomaly reporting

---

## Portfolio

**Andrew Ewuola**
Blockchain Intelligence Analyst

Portfolio: dune.com/ndrew44b
LinkedIn: linkedin.com/in/n-drew-ewuola-775345252
