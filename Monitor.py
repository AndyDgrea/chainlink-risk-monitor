"""
Chainlink Oracle Feed Risk Monitor
====================================
Monitors Chainlink price feeds on Ethereum for:
- Stale feeds (not updated recently)
- Price deviation anomalies (abnormal jumps between updates)
- Transmitter concentration risk (one node dominating submissions)

Uses free public RPC - no API key required.
Author: Andrew Ewuola
"""

from web3 import Web3
import json
import time
from datetime import datetime, timezone
from collections import Counter

# ── Configuration ──────────────────────────────────────────────────────────────

# Free public Ethereum RPC endpoints (no API key needed)
PUBLIC_RPCS = [
    "https://eth.llamarpc.com",
    "https://rpc.ankr.com/eth",
    "https://ethereum.publicnode.com",
]

# Chainlink Aggregator ABI — only the functions we need
AGGREGATOR_ABI = json.loads("""[
  {"inputs":[],"name":"latestRoundData","outputs":[
    {"name":"roundId","type":"uint80"},
    {"name":"answer","type":"int256"},
    {"name":"startedAt","type":"uint256"},
    {"name":"updatedAt","type":"uint256"},
    {"name":"answeredInRound","type":"uint80"}
  ],"stateMutability":"view","type":"function"},
  {"inputs":[],"name":"decimals","outputs":[{"name":"","type":"uint8"}],"stateMutability":"view","type":"function"},
  {"inputs":[],"name":"description","outputs":[{"name":"","type":"string"}],"stateMutability":"view","type":"function"},
  {"inputs":[{"name":"_roundId","type":"uint80"}],"name":"getRoundData","outputs":[
    {"name":"roundId","type":"uint80"},
    {"name":"answer","type":"int256"},
    {"name":"startedAt","type":"uint256"},
    {"name":"updatedAt","type":"uint256"},
    {"name":"answeredInRound","type":"uint80"}
  ],"stateMutability":"view","type":"function"},
  {"anonymous":false,"inputs":[
    {"indexed":true,"name":"roundId","type":"uint80"},
    {"indexed":true,"name":"transmitter","type":"address"},
    {"indexed":false,"name":"answer","type":"int256"},
    {"indexed":false,"name":"updatedAt","type":"uint256"}
  ],"name":"AnswerUpdated","type":"event"}
]""")

# Top Chainlink price feeds on Ethereum
FEEDS = {
    "ETH/USD":  "0x5f4eC3Df9cbd43714FE2740f5E3616155c5b8419",
    "BTC/USD":  "0xF4030086522a5bEEa4988F8cA5B36dbC97BeE88b",
    "LINK/USD": "0x2c1d072e956AFFC0D435Cb7AC38EF18d24d9127c",
    "DAI/USD":  "0xAed0c38402a5d19df6E4c03F4E2DceD6e29c1ee9",
    "USDC/USD": "0x8fFfFfd4AfB6115b954Bd326cbe7B4BA576818f6",
}

# Risk thresholds
STALE_THRESHOLD_SECONDS = 3600       # Flag feed as stale if not updated in 1 hour
DEVIATION_THRESHOLD_PCT  = 1.0       # Flag if price moves more than 1% between rounds
CONCENTRATION_THRESHOLD  = 0.5       # Flag if one transmitter submits >50% of rounds
ROUNDS_TO_ANALYZE        = 10        # Number of historical rounds to analyze


# ── RPC Connection ─────────────────────────────────────────────────────────────

def connect_rpc():
    """Try public RPCs until one connects."""
    for rpc in PUBLIC_RPCS:
        try:
            w3 = Web3(Web3.HTTPProvider(rpc, request_kwargs={"timeout": 10}))
            if w3.is_connected():
                print(f"✅ Connected to: {rpc}\n")
                return w3
        except Exception:
            continue
    raise ConnectionError("❌ Could not connect to any public RPC. Check your internet connection.")


# ── Feed Analysis ──────────────────────────────────────────────────────────────

def get_latest_round(contract):
    """Fetch the latest round data from the feed."""
    data = contract.functions.latestRoundData().call()
    decimals = contract.functions.decimals().call()
    return {
        "round_id":    data[0],
        "price":       data[1] / (10 ** decimals),
        "started_at":  data[2],
        "updated_at":  data[3],
        "decimals":    decimals,
    }


def check_staleness(updated_at):
    """Check if the feed has gone stale."""
    now = int(time.time())
    age_seconds = now - updated_at
    is_stale = age_seconds > STALE_THRESHOLD_SECONDS
    return {
        "age_seconds": age_seconds,
        "age_minutes": round(age_seconds / 60, 1),
        "is_stale":    is_stale,
        "last_update": datetime.fromtimestamp(updated_at, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    }


def check_deviation(contract, latest_round_id, decimals):
    """
    Analyze price deviation across recent rounds.
    Flags if price moves more than threshold between consecutive rounds.
    """
    deviations = []
    prices = []

    for i in range(ROUNDS_TO_ANALYZE):
        try:
            round_id = latest_round_id - i
            if round_id <= 0:
                break
            data = contract.functions.getRoundData(round_id).call()
            price = data[1] / (10 ** decimals)
            prices.append({"round_id": round_id, "price": price, "updated_at": data[3]})
        except Exception:
            continue

    # Calculate deviation between consecutive rounds
    for i in range(len(prices) - 1):
        current = prices[i]["price"]
        previous = prices[i + 1]["price"]
        if previous == 0:
            continue
        pct_change = abs((current - previous) / previous) * 100
        deviations.append({
            "from_round": prices[i + 1]["round_id"],
            "to_round":   prices[i]["round_id"],
            "from_price": round(previous, 4),
            "to_price":   round(current, 4),
            "deviation_pct": round(pct_change, 4),
            "flagged": pct_change > DEVIATION_THRESHOLD_PCT
        })

    max_deviation = max((d["deviation_pct"] for d in deviations), default=0)
    flagged_count = sum(1 for d in deviations if d["flagged"])

    return {
        "rounds_analyzed": len(prices),
        "max_deviation_pct": round(max_deviation, 4),
        "flagged_deviations": flagged_count,
        "deviation_risk": flagged_count > 0,
        "detail": deviations
    }


def check_transmitter_concentration(w3, contract, latest_round_id):
    """
    Analyze transmitter concentration across recent rounds.
    High concentration = single node dominating = centralization risk.
    """
    transmitters = []

    for i in range(ROUNDS_TO_ANALYZE):
        round_id = latest_round_id - i
        if round_id <= 0:
            break
        try:
            # Fetch AnswerUpdated events for this round
            round_filter = contract.events.AnswerUpdated.create_filter(
                fromBlock=max(0, w3.eth.block_number - 5000),
                toBlock="latest",
                argument_filters={"roundId": round_id}
            )
            events = round_filter.get_all_entries()
            for e in events:
                transmitters.append(e["args"]["transmitter"])
        except Exception:
            continue

    if not transmitters:
        return {
            "note": "Transmitter data unavailable via public RPC (requires archive node for full history)",
            "concentration_risk": False
        }

    counts = Counter(transmitters)
    total = len(transmitters)
    top_transmitter, top_count = counts.most_common(1)[0]
    concentration = top_count / total

    return {
        "total_submissions": total,
        "unique_transmitters": len(counts),
        "top_transmitter": top_transmitter,
        "top_transmitter_share": round(concentration * 100, 1),
        "concentration_risk": concentration > CONCENTRATION_THRESHOLD,
        "transmitter_breakdown": dict(counts.most_common(5))
    }


# ── Risk Scoring ───────────────────────────────────────────────────────────────

def calculate_risk_score(staleness, deviation, concentration):
    """
    Calculate an overall risk score for the feed.
    Score: 0 (healthy) to 100 (critical)
    """
    score = 0

    # Staleness risk: up to 40 points
    if staleness["is_stale"]:
        score += 40
    elif staleness["age_seconds"] > STALE_THRESHOLD_SECONDS * 0.75:
        score += 20

    # Deviation risk: up to 40 points
    if deviation["deviation_risk"]:
        score += min(40, deviation["flagged_deviations"] * 10)

    # Concentration risk: up to 20 points
    if concentration.get("concentration_risk"):
        score += 20

    if score == 0:
        label = "🟢 HEALTHY"
    elif score <= 20:
        label = "🟡 LOW RISK"
    elif score <= 50:
        label = "🟠 MEDIUM RISK"
    else:
        label = "🔴 HIGH RISK"

    return score, label


# ── Report Output ──────────────────────────────────────────────────────────────

def print_feed_report(feed_name, address, staleness, deviation, concentration, score, label):
    """Print a clean risk report for a single feed."""
    print("=" * 65)
    print(f"  FEED: {feed_name}")
    print(f"  Address: {address}")
    print(f"  Risk Score: {score}/100  {label}")
    print("=" * 65)

    # Staleness
    stale_flag = "⚠️  STALE" if staleness["is_stale"] else "✅ Fresh"
    print(f"\n  📅 STALENESS CHECK  [{stale_flag}]")
    print(f"     Last Update : {staleness['last_update']}")
    print(f"     Feed Age    : {staleness['age_minutes']} minutes")

    # Deviation
    dev_flag = "⚠️  ANOMALY DETECTED" if deviation["deviation_risk"] else "✅ Normal"
    print(f"\n  📊 DEVIATION CHECK  [{dev_flag}]")
    print(f"     Rounds Analyzed    : {deviation['rounds_analyzed']}")
    print(f"     Max Deviation      : {deviation['max_deviation_pct']}%")
    print(f"     Flagged Deviations : {deviation['flagged_deviations']}")

    if deviation["detail"]:
        print(f"     Recent Rounds:")
        for d in deviation["detail"][:3]:
            flag = " ⚠️" if d["flagged"] else ""
            print(f"       Round {d['from_round']}→{d['to_round']}: "
                  f"${d['from_price']} → ${d['to_price']} "
                  f"({d['deviation_pct']}%){flag}")

    # Concentration
    print(f"\n  🔍 TRANSMITTER CONCENTRATION CHECK")
    if "note" in concentration:
        print(f"     {concentration['note']}")
    else:
        conc_flag = "⚠️  HIGH CONCENTRATION" if concentration["concentration_risk"] else "✅ Distributed"
        print(f"     Status             : {conc_flag}")
        print(f"     Unique Transmitters: {concentration['unique_transmitters']}")
        print(f"     Top Transmitter    : {concentration['top_transmitter']}")
        print(f"     Top Share          : {concentration['top_transmitter_share']}%")

    print()


def print_summary(results):
    """Print a summary risk table across all feeds."""
    print("\n" + "=" * 65)
    print("  RISK SUMMARY — CHAINLINK FEED MONITOR")
    print(f"  Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}")
    print("=" * 65)
    print(f"  {'Feed':<12} {'Score':>6}  {'Risk Level':<20} {'Stale':>6}  {'Dev':>5}")
    print("  " + "-" * 55)
    for r in results:
        stale = "YES" if r["staleness"]["is_stale"] else "no"
        dev   = "YES" if r["deviation"]["deviation_risk"] else "no"
        print(f"  {r['name']:<12} {r['score']:>5}/100  {r['label']:<20} {stale:>6}  {dev:>5}")
    print("=" * 65)


# ── Main ───────────────────────────────────────────────────────────────────────

def main():
    print("\n🔗 CHAINLINK ORACLE FEED RISK MONITOR")
    print("━" * 65)
    print(f"Monitoring {len(FEEDS)} feeds on Ethereum Mainnet")
    print(f"Thresholds: Stale>{STALE_THRESHOLD_SECONDS//60}min | "
          f"Deviation>{DEVIATION_THRESHOLD_PCT}% | "
          f"Concentration>{int(CONCENTRATION_THRESHOLD*100)}%")
    print("━" * 65 + "\n")

    w3 = connect_rpc()
    results = []

    for i, (feed_name, address) in enumerate(FEEDS.items()):
        if i > 0:
            print("  ⏸  Waiting 8s to avoid rate limiting...")
            time.sleep(8)
        print(f"⏳ Analyzing {feed_name}...")
        try:
            contract = w3.eth.contract(
                address=Web3.to_checksum_address(address),
                abi=AGGREGATOR_ABI
            )

            latest    = get_latest_round(contract)
            staleness = check_staleness(latest["updated_at"])
            deviation = check_deviation(contract, latest["round_id"], latest["decimals"])
            concentration = check_transmitter_concentration(w3, contract, latest["round_id"])
            score, label  = calculate_risk_score(staleness, deviation, concentration)

            print_feed_report(feed_name, address, staleness, deviation, concentration, score, label)

            results.append({
                "name": feed_name,
                "score": score,
                "label": label,
                "staleness": staleness,
                "deviation": deviation,
                "concentration": concentration
            })

        except Exception as e:
            print(f"  ❌ Error analyzing {feed_name}: {e}\n")

    print_summary(results)

    # Flag any critical feeds
    critical = [r for r in results if r["score"] >= 50]
    if critical:
        print(f"\n⚠️  ALERT: {len(critical)} feed(s) require immediate attention:")
        for r in critical:
            print(f"   → {r['name']} (Score: {r['score']}/100)")
    else:
        print("\n✅ All feeds within normal risk parameters.")

    print()


if __name__ == "__main__":
    main()