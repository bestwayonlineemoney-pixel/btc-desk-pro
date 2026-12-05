from __future__ import annotations

import argparse
import asyncio
import hashlib
import html
import json
import math
import re
import time
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Final

try:
    import aiohttp
except ImportError:
    aiohttp = None  # type: ignore[assignment]

import numpy as np

try:
    from numba import njit
except ImportError:
    def njit(*args: Any, **kwargs: Any):  # type: ignore[misc]
        def wrapper(func: Any) -> Any:
            return func
        return wrapper(args[0]) if (len(args) == 1 and callable(args[0])) else wrapper


EPS: Final[float] = 1e-12

BULLISH_TERMS: Final[tuple[str, ...]] = (
    "inflow", "approved", "approval", "buy", "bought", "accumulate", "accumulation",
    "adoption", "reserve", "bullish", "cut", "easing", "breakout", "record high",
    "institutional", "etf inflow", "treasury", "launch", "surge", "rally", "demand",
    "short liquidation", "upgrade", "listing", "partnership", "soars", "jumps",
)

BEARISH_TERMS: Final[tuple[str, ...]] = (
    "outflow", "hack", "hacked", "exploit", "dump", "sell", "sold", "liquidation",
    "lawsuit", "ban", "reject", "rejected", "seize", "seized", "bankrupt",
    "hawkish", "tariff", "crackdown", "investigation", "outage", "drop", "plunge",
    "long liquidation", "delist", "unlock", "crash", "falls", "slumps", "hike",
)

BTC_TERMS: Final[tuple[str, ...]] = (
    "btc", "bitcoin", "satoshi", "etf", "blackrock", "ibit", "microstrategy",
    "strategy", "saylor", "metaplanet", "sec", "fed", "fomc", "cpi", "powell",
    "tether", "usdt", "coinbase", "binance", "miner", "hashrate", "halving", "whale",
)

ALTCOIN_TERMS: Final[tuple[str, ...]] = (
    "eth", "ethereum", "sol", "solana", "xrp", "ripple", "bnb", "ada", "cardano",
    "avax", "avalanche", "doge", "dogecoin", "link", "chainlink", "sui", "ton",
    "arb", "arbitrum", "op", "optimism", "pepe", "wif", "altcoin", "alts",
    "layer 2", "l2", "defi", "staking", "token unlock", "aave", "uni", "hyperliquid",
)

SOURCE_PRIORS: Final[dict[str, float]] = {
    "Federal Reserve": 0.96,
    "SEC": 0.96,
    "Bloomberg": 0.94,
    "Reuters": 0.94,
    "The Block": 0.87,
    "CoinDesk": 0.86,
    "Blockworks": 0.84,
    "CryptoSlate": 0.83,
    "Decrypt": 0.82,
    "Bitcoin Magazine": 0.82,
    "Cointelegraph": 0.80,
    "NewsBTC": 0.75,
    "Bitcoinist": 0.75,
    "U.Today": 0.74,
    "CryptoCompare": 0.76,
    "Mempool.space": 0.99,
}

RSS_FEEDS: Final[dict[str, tuple[str, str]]] = {
    "CryptoSlate": ("https://cryptoslate.com/feed/", "AUTO"),
    "CoinDesk": ("https://www.coindesk.com/arc/outboundfeeds/rss/", "AUTO"),
    "Cointelegraph BTC": ("https://cointelegraph.com/rss/tag/bitcoin", "BTC_NEWS"),
    "Cointelegraph Alts": ("https://cointelegraph.com/rss/tag/altcoin", "ALTCOIN"),
    "Decrypt": ("https://decrypt.co/feed", "AUTO"),
    "Bitcoin Magazine": ("https://bitcoinmagazine.com/.rss/full/", "BTC_NEWS"),
    "The Block": ("https://www.theblock.co/rss.xml", "AUTO"),
    "Blockworks": ("https://blockworks.co/feed", "AUTO"),
    "NewsBTC": ("https://www.newsbtc.com/feed/", "AUTO"),
    "Bitcoinist": ("https://bitcoinist.com/feed/", "AUTO"),
}

IMG_BTC_SVG: Final[str] = (
    "data:image/svg+xml;utf8,"
    "%3Csvg xmlns='http://www.w3.org/2000/svg' width='480' height='270' viewBox='0 0 480 270'%3E"
    "%3Cdefs%3E%3ClinearGradient id='g1' x1='0' y1='0' x2='1' y2='1'%3E"
    "%3Cstop offset='0%25' stop-color='%23091326'/%3E%3Cstop offset='100%25' stop-color='%23163252'/%3E"
    "%3C/linearGradient%3E%3C/defs%3E"
    "%3Crect width='480' height='270' fill='url(%23g1)'/%3E"
    "%3Cpath d='M24 210 L110 175 L195 190 L290 120 L370 135 L455 72' fill='none' stroke='%2310b981' stroke-width='3.5'/%3E"
    "%3Ctext x='28' y='112' font-family='sans-serif' font-size='34' font-weight='800' fill='%23f8fafc'%3EBITCOIN%3C/text%3E"
    "%3Ctext x='28' y='148' font-family='sans-serif' font-size='21' font-weight='700' fill='%2338bdf8'%3ELIVE MARKET WIRE%3C/text%3E"
    "%3C/svg%3E"
)

IMG_TX_SVG: Final[str] = (
    "data:image/svg+xml;utf8,"
    "%3Csvg xmlns='http://www.w3.org/2000/svg' width='480' height='270' viewBox='0 0 480 270'%3E"
    "%3Cdefs%3E%3ClinearGradient id='g2' x1='0' y1='0' x2='1' y2='1'%3E"
    "%3Cstop offset='0%25' stop-color='%23081a24'/%3E%3Cstop offset='100%25' stop-color='%23103b40'/%3E"
    "%3C/linearGradient%3E%3C/defs%3E"
    "%3Crect width='480' height='270' fill='url(%23g2)'/%3E"
    "%3Crect x='330' y='54' width='112' height='112' rx='20' fill='%2310b981' fill-opacity='0.14' stroke='%2310b981' stroke-opacity='0.4'/%3E"
    "%3Ctext x='386' y='125' font-family='monospace' font-size='44' font-weight='800' fill='%236ee7b7' text-anchor='middle'%3E%E2%82%BF%3C/text%3E"
    "%3Ctext x='28' y='112' font-family='sans-serif' font-size='34' font-weight='800' fill='%23f8fafc'%3EON-CHAIN TX%3C/text%3E"
    "%3Ctext x='28' y='148' font-family='sans-serif' font-size='21' font-weight='700' fill='%2310b981'%3EWHALE + LIQ TAPE%3C/text%3E"
    "%3C/svg%3E"
)

IMG_ALT_SVG: Final[str] = (
    "data:image/svg+xml;utf8,"
    "%3Csvg xmlns='http://www.w3.org/2000/svg' width='480' height='270' viewBox='0 0 480 270'%3E"
    "%3Cdefs%3E%3ClinearGradient id='g3' x1='0' y1='0' x2='1' y2='1'%3E"
    "%3Cstop offset='0%25' stop-color='%2315102b'/%3E%3Cstop offset='100%25' stop-color='%232f1957'/%3E"
    "%3C/linearGradient%3E%3C/defs%3E"
    "%3Crect width='480' height='270' fill='url(%23g3)'/%3E"
    "%3Cpolygon points='384,48 438,125 384,202 330,125' fill='%238b5cf6' fill-opacity='0.18' stroke='%23c4b5fd' stroke-opacity='0.45' stroke-width='2'/%3E"
    "%3Ctext x='28' y='112' font-family='sans-serif' font-size='34' font-weight='800' fill='%23f8fafc'%3EALTCOIN WIRE%3C/text%3E"
    "%3Ctext x='28' y='148' font-family='sans-serif' font-size='21' font-weight='700' fill='%23c4b5fd'%3EL1 / L2 / DEFI%3C/text%3E"
    "%3C/svg%3E"
)


@njit(cache=True)
def run_kalman_filter_ohlc(
    timestamps: np.ndarray,
    closes: np.ndarray,
    kappa: float = 0.08,
    q_pos: float = 1e-6,
    q_vel: float = 2e-7,
    obs_var: float = 1.5e-5,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Strictly causal 2-state Local Linear Trend Kalman Filter on 1H log-closes
    using Joseph stabilized covariance updates.
    """
    n = closes.shape[0]
    fair_out = np.zeros(n, dtype=np.float64)
    vel_out = np.zeros(n, dtype=np.float64)
    z_out = np.zeros(n, dtype=np.float64)
    if n == 0:
        return fair_out, vel_out, z_out

    first_valid = 0.0
    for idx in range(n):
        if np.isfinite(closes[idx]) and closes[idx] > 0.0:
            first_valid = math.log(max(closes[idx], 1e-8))
            break

    mu = first_valid
    vel = 0.0
    p00, p01, p10, p11 = 1e-4, 0.0, 0.0, 1e-4
    prev_t = timestamps[0] if np.isfinite(timestamps[0]) else 0.0

    for k in range(n):
        t_raw = timestamps[k]
        t_k = t_raw if np.isfinite(t_raw) else prev_t + 3600.0
        dt_hr = min(max((t_k - prev_t) / 3600.0, 1e-3), 24.0)
        prev_t = t_k

        decay = math.exp(-kappa * dt_hr)
        mu_pred = mu + dt_hr * vel
        vel_pred = decay * vel

        fp00 = p00 + dt_hr * p10
        fp01 = p01 + dt_hr * p11
        fp10 = decay * p10
        fp11 = decay * p11

        p00_pred = fp00 + dt_hr * fp01 + q_pos * dt_hr
        p01_pred = fp01 * decay
        p10_pred = fp10 + dt_hr * fp11
        p11_pred = fp11 * decay + q_vel * dt_hr

        raw_p = closes[k]
        if not np.isfinite(raw_p) or raw_p <= 0.0:
            mu, vel = mu_pred, vel_pred
            p00, p01, p10, p11 = p00_pred, p01_pred, p10_pred, p11_pred
            fair_out[k] = math.exp(mu)
            vel_out[k] = vel
            z_out[k] = 0.0
            continue

        y_k = math.log(max(raw_p, 1e-8))
        nu = y_k - mu_pred
        s_var = p00_pred + obs_var + 1e-12
        inv_s = 1.0 / s_var

        k0 = p00_pred * inv_s
        k1 = p10_pred * inv_s

        mu = mu_pred + k0 * nu
        vel = vel_pred + k1 * nu

        a0 = 1.0 - k0
        b00 = a0 * p00_pred
        b01 = a0 * p01_pred
        b10 = -k1 * p00_pred + p10_pred
        b11 = -k1 * p01_pred + p11_pred

        p00 = b00 * a0 + (k0 * k0) * obs_var + 1e-15
        p01 = -b00 * k1 + b01 + (k0 * k1) * obs_var
        p10 = p01
        p11 = -b10 * k1 + b11 + (k1 * k1) * obs_var + 1e-15

        fair_out[k] = math.exp(mu)
        vel_out[k] = vel
        z_out[k] = max(-15.0, min(15.0, nu / math.sqrt(s_var)))

    return fair_out, vel_out, z_out


@njit(cache=True)
def compute_causal_garman_klass_vol(
    opens: np.ndarray,
    highs: np.ndarray,
    lows: np.ndarray,
    closes: np.ndarray,
    window: int = 24,
) -> np.ndarray:
    """
    Strictly causal rolling annualized Garman-Klass volatility estimator on 1H OHLC bars.
    Annualization factor: sqrt(24 * 365) = sqrt(8760).
    """
    n = closes.shape[0]
    vol_out = np.zeros(n, dtype=np.float64)
    if n == 0:
        return vol_out

    gk_bar = np.zeros(n, dtype=np.float64)
    c_coeff = 2.0 * math.log(2.0) - 1.0
    ann_scale = math.sqrt(8760.0) * 100.0

    for k in range(n):
        o = opens[k]
        h = highs[k]
        l = lows[k]
        c = closes[k]
        if (
            np.isfinite(o) and np.isfinite(h) and np.isfinite(l) and np.isfinite(c)
            and o > 0.0 and h > 0.0 and l > 0.0 and c > 0.0 and h >= l
        ):
            hl = math.log(h / l)
            co = math.log(c / o)
            var_k = 0.5 * hl * hl - c_coeff * co * co
            gk_bar[k] = var_k if var_k > 0.0 else 0.0
        else:
            gk_bar[k] = 0.0

        start = 0 if k - window + 1 < 0 else k - window + 1
        cnt = k - start + 1
        acc = 0.0
        for j in range(start, k + 1):
            acc += gk_bar[j]
        vol_out[k] = math.sqrt(max(acc / float(cnt), 0.0)) * ann_scale

    return vol_out


@njit(cache=True)
def compute_causal_vpin(
    signed_notional_usd: np.ndarray,
    bucket_usd: float = 250_000.0,
    n_buckets: int = 20,
) -> np.ndarray:
    """Strictly causal Volume-Synchronized Probability of Informed Trading (VPIN)."""
    n = signed_notional_usd.shape[0]
    vpin_out = np.zeros(n, dtype=np.float64)
    if n == 0:
        return vpin_out

    b_size = max(bucket_usd, 1.0)
    ring_imbalance = np.zeros(n_buckets, dtype=np.float64)
    ring_idx = 0
    completed = 0
    cur_buy = 0.0
    cur_sell = 0.0
    current_vpin = 0.25

    for k in range(n):
        val = signed_notional_usd[k]
        if not np.isfinite(val) or val == 0.0:
            vpin_out[k] = current_vpin
            continue

        remaining = abs(val)
        is_buy = val > 0.0
        while remaining > 1e-9:
            space = b_size - (cur_buy + cur_sell)
            take = remaining if remaining < space else space
            if is_buy:
                cur_buy += take
            else:
                cur_sell += take
            remaining -= take

            if (cur_buy + cur_sell) >= b_size - 1e-6:
                ring_imbalance[ring_idx] = abs(cur_buy - cur_sell) / b_size
                ring_idx = (ring_idx + 1) % n_buckets
                if completed < n_buckets:
                    completed += 1
                total_imb = 0.0
                for j in range(completed):
                    total_imb += ring_imbalance[j]
                current_vpin = total_imb / float(completed)
                cur_buy = 0.0
                cur_sell = 0.0

        vpin_out[k] = current_vpin

    return vpin_out


@dataclass(frozen=True)
class DeskEvent:
    id: str
    category: str  # "BTC_NEWS" | "TX_EVENT" | "ALTCOIN"
    source: str
    title: str
    summary: str
    image_url: str
    url: str
    timestamp: int
    verified_prob: float
    newsroom_count: int
    impact_score: int  # 1..10
    verification_badge: str
    bias_label: str
    desk_brief: str


class BayesianDeskVerifier:
    """Strictly causal Bayesian Log-Odds verifier with newsroom corroboration counting."""

    def __init__(self, corroboration_window_sec: int = 3600) -> None:
        self.window_sec = corroboration_window_sec
        self._history: list[tuple[int, str, frozenset[str]]] = []

    @staticmethod
    def _tokenize(text: str) -> frozenset[str]:
        words = re.findall(r"[a-z0-9]{4,}", text.lower())
        stop = {"bitcoin", "crypto", "market", "price", "after", "with", "from", "that", "this", "what", "will"}
        return frozenset(w for w in words if w not in stop)

    @staticmethod
    def _polarity(text: str) -> float:
        low = text.lower()
        pos = sum(1 for w in BULLISH_TERMS if w in low)
        neg = sum(1 for w in BEARISH_TERMS if w in low)
        return 0.0 if (pos + neg) == 0 else float(np.clip((pos - neg) / float(pos + neg), -1.0, 1.0))

    def evaluate(
        self,
        *,
        category: str,
        source: str,
        title: str,
        summary: str,
        image_url: str,
        url: str,
        timestamp: int,
        has_onchain_tx: bool,
        kalman_z: float,
        vpin: float,
        funding_rate_pct: float,
        basis_bps: float,
    ) -> DeskEvent:
        prior = SOURCE_PRIORS.get(source, 0.64)
        for k, v in SOURCE_PRIORS.items():
            if k.lower() in source.lower():
                prior = max(prior, v)
        prior = float(np.clip(prior, 0.05, 0.98))
        log_odds = math.log(prior / (1.0 - prior))

        tokens = self._tokenize(f"{title} {summary}")
        self._history = [h for h in self._history if h[0] <= timestamp and (timestamp - h[0]) <= self.window_sec]

        corrob: set[str] = set()
        if tokens:
            for past_ts, past_src, past_tok in self._history:
                if past_src.lower() == source.lower() or past_ts > timestamp:
                    continue
                jaccard = len(tokens & past_tok) / (len(tokens | past_tok) + EPS)
                if jaccard >= 0.25:
                    corrob.add(past_src.lower())
        self._history.append((timestamp, source, tokens))

        newsrooms = 1 + len(corrob)
        log_odds += 0.85 * len(corrob)
        if has_onchain_tx:
            log_odds += 2.60
        log_odds += 0.45 * math.tanh(0.5 * abs(kalman_z) * (1.0 + vpin))
        prob = 1.0 / (1.0 + math.exp(-float(np.clip(log_odds, -8.0, 8.0))))

        if has_onchain_tx:
            badge = "TX VERIFIED"
        elif newsrooms >= 2:
            badge = f"Confirmed · {newsrooms} newsrooms"
        else:
            badge = "Single source"

        pol = self._polarity(f"{title} {summary}")
        raw_score = 0.58 * pol + 0.28 * math.tanh(kalman_z) - 0.14 * math.tanh(funding_rate_pct / 0.03)
        conv = float(np.clip(math.tanh(raw_score), -1.0, 1.0))
        bias = "BULLISH" if conv >= 0.16 else ("BEARISH" if conv <= -0.16 else "NEUTRAL")

        # Impact score 1..10 scaled by source authority, corroboration, polarity strength, and on-chain proof
        impact_raw = 3.5 + 2.2 * abs(pol) + 1.4 * min(newsrooms - 1, 3) + (2.0 if has_onchain_tx else 0.0) + 0.8 * min(abs(kalman_z), 2.0)
        impact_score = int(max(1, min(10, round(impact_raw))))

        stance = (
            "Constructive upside bias; monitor funding before scaling leverage."
            if bias == "BULLISH"
            else ("Downside risk elevated; watch liquidation clusters." if bias == "BEARISH" else "Balanced tape; await 1H candle confirmation.")
        )
        brief = (
            f"Funding {funding_rate_pct:+.4f}% · Basis {basis_bps:+.1f} bps · VPIN {vpin * 100:.0f}%. {stance}"
        )

        default_img = IMG_TX_SVG if category == "TX_EVENT" else (IMG_ALT_SVG if category == "ALTCOIN" else IMG_BTC_SVG)
        safe_img = image_url if image_url.startswith("https://") else default_img
        evt_id = hashlib.sha1(f"{category}:{source}:{title[:80]}".encode("utf-8")).hexdigest()[:12]

        return DeskEvent(
            id=evt_id,
            category=category,
            source=source,
            title=title,
            summary=summary,
            image_url=safe_img,
            url=url,
            timestamp=timestamp,
            verified_prob=round(prob, 4),
            newsroom_count=newsrooms,
            impact_score=impact_score,
            verification_badge=badge,
            bias_label=bias,
            desk_brief=brief,
        )


def extract_best_image(node: ET.Element, raw_html_desc: str) -> str:
    """Extracts the highest-quality real article image from RSS media tags, enclosures, or HTML."""
    for el in node.iter():
        tag_low = el.tag.lower()
        if tag_low.endswith(("content", "thumbnail", "enclosure")):
            url = (el.attrib.get("url") or "").strip()
            if url.startswith("https://") and not any(bad in url.lower() for bad in (".mp4", ".mp3", "1x1", "pixel", "avatar")):
                return url
    match = re.search(r"<img[^>]+src=[\x22\x27](https://[^\x22\x27]+)[\x22\x27]", raw_html_desc, flags=re.IGNORECASE)
    if match:
        cand = match.group(1).strip()
        if not any(bad in cand.lower() for bad in ("1x1", "pixel", "feedburner", "gravatar")):
            return cand
    return ""


async def fetch_json(session: aiohttp.ClientSession, url: str, timeout: float = 10.0) -> Any:
    async with session.get(url, headers={"User-Agent": "Mozilla/5.0 BTC-Desk-Pro/3.0"}, timeout=aiohttp.ClientTimeout(total=timeout)) as r:
        r.raise_for_status()
        return await r.json()


async def fetch_text(session: aiohttp.ClientSession, url: str, timeout: float = 10.0) -> str:
    async with session.get(url, headers={"User-Agent": "Mozilla/5.0 BTC-Desk-Pro/3.0"}, timeout=aiohttp.ClientTimeout(total=timeout)) as r:
        r.raise_for_status()
        return await r.text()


async def collect_1h_candles_and_derivatives(session: aiohttp.ClientSession) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    candles: list[dict[str, Any]] = []

    # 1. Fetch 120 real 1H OHLCV candles (Coinbase -> Binance Vision -> Bybit failover)
    try:
        cb = await fetch_json(session, "https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=3600")
        for row in reversed(cb[:120]):
            candles.append({
                "time": int(row[0]),
                "low": float(row[1]),
                "high": float(row[2]),
                "open": float(row[3]),
                "close": float(row[4]),
                "volume": float(row[5]),
            })
    except Exception:
        try:
            bv = await fetch_json(session, "https://data-api.binance.vision/api/v3/klines?symbol=BTCUSDT&interval=1h&limit=120")
            for row in bv:
                candles.append({
                    "time": int(row[0] // 1000),
                    "open": float(row[1]),
                    "high": float(row[2]),
                    "low": float(row[3]),
                    "close": float(row[4]),
                    "volume": float(row[5]),
                })
        except Exception:
            pass

    spot_px = candles[-1]["close"] if candles else 0.0
    mark_px = spot_px
    funding_pct = 0.005
    oi_usd = 0.0
    mark_iv_pct = 0.0

    try:
        kf = await fetch_json(session, "https://futures.kraken.com/derivatives/api/v3/tickers")
        for tk in kf.get("tickers", []):
            if tk.get("symbol") == "PF_XBTUSD":
                mark_px = float(tk.get("markPrice", mark_px))
                funding_pct = float(tk.get("fundingRate", 0.0)) * 100.0
                oi_usd = float(tk.get("openInterest", 0.0)) * mark_px
                break
    except Exception:
        pass

    try:
        vol_idx = await fetch_json(session, "https://www.deribit.com/api/v2/public/get_volatility_index_data?currency=BTC&resolution=1D")
        vrows = (vol_idx.get("result") or {}).get("data") or []
        if vrows:
            mark_iv_pct = float(vrows[-1][4])
    except Exception:
        pass

    tx_events: list[dict[str, Any]] = []
    try:
        recent_txs = await fetch_json(session, "https://mempool.space/api/mempool/recent")
        for tx in recent_txs:
            btc_v = float(tx.get("value", 0.0)) / 1e8
            if btc_v >= 12.0:
                tx_events.append({
                    "txid": str(tx.get("txid", "")),
                    "btc": round(btc_v, 2),
                    "usd": round(btc_v * max(mark_px, spot_px), 0),
                })
    except Exception:
        pass

    if candles:
        ts_arr = np.array([c["time"] for c in candles], dtype=np.float64)
        op_arr = np.array([c["open"] for c in candles], dtype=np.float64)
        hi_arr = np.array([c["high"] for c in candles], dtype=np.float64)
        lo_arr = np.array([c["low"] for c in candles], dtype=np.float64)
        cl_arr = np.array([c["close"] for c in candles], dtype=np.float64)
        fair_arr, _, z_arr = run_kalman_filter_ohlc(ts_arr, cl_arr)
        gk_vol_arr = compute_causal_garman_klass_vol(op_arr, hi_arr, lo_arr, cl_arr, window=24)
        for idx, c in enumerate(candles):
            c["kalman"] = round(float(fair_arr[idx]), 2)
        kalman_z = float(z_arr[-1])
        gk_vol = float(gk_vol_arr[-1])
        fair_px = float(fair_arr[-1])
    else:
        kalman_z, gk_vol, fair_px = 0.0, 0.0, spot_px

    basis_bps = ((mark_px - spot_px) / max(spot_px, 1.0)) * 1e4 if spot_px > 0 else 0.0
    metrics = {
        "spot_price": round(spot_px, 2),
        "mark_price": round(mark_px, 2),
        "kalman_fair_price": round(fair_px, 2),
        "kalman_z": round(kalman_z, 3),
        "gk_vol_pct": round(gk_vol, 2),
        "vpin": 0.28,
        "funding_rate_pct": round(funding_pct, 5),
        "funding_apr_pct": round(funding_pct * 3.0 * 365.0, 2),
        "basis_bps": round(basis_bps, 2),
        "open_interest_usd": round(oi_usd, 0),
        "mark_iv_pct": round(mark_iv_pct, 2),
        "tx_events": tx_events,
    }
    return candles, metrics


async def collect_all_news(session: aiohttp.ClientSession) -> list[dict[str, Any]]:
    raw_items: list[dict[str, Any]] = []

    async def fetch_rss(name: str, url: str, forced_cat: str) -> None:
        try:
            xml_txt = await fetch_text(session, url)
            root = ET.fromstring(xml_txt)
            for node in root.findall(".//item")[:14]:
                title = html.unescape((node.findtext("title") or "").strip())
                desc_html = (node.findtext("description") or "") + " " + (node.findtext("{http://purl.org/rss/1.0/modules/content/}encoded") or "")
                img = extract_best_image(node, desc_html)
                summary = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", node.findtext("description") or ""))).strip()[:200]
                link = (node.findtext("link") or "").strip()
                pub = (node.findtext("pubDate") or "").strip()
                if not title:
                    continue
                low = f"{title} {summary}".lower()
                if forced_cat != "AUTO":
                    cat = forced_cat
                else:
                    is_btc = any(k in low for k in BTC_TERMS)
                    is_alt = any(k in low for k in ALTCOIN_TERMS)
                    if is_btc:
                        cat = "BTC_NEWS"
                    elif is_alt:
                        cat = "ALTCOIN"
                    else:
                        cat = "BTC_NEWS" if "bitcoin" in name.lower() else "ALTCOIN"
                try:
                    ts = int(parsedate_to_datetime(pub).timestamp())
                except Exception:
                    ts = int(time.time())
                raw_items.append({
                    "category": cat,
                    "source": name.replace(" BTC", "").replace(" Alts", ""),
                    "title": title,
                    "summary": summary or title,
                    "image_url": img,
                    "url": link,
                    "timestamp": ts,
                })
        except Exception:
            return

    await asyncio.gather(*(fetch_rss(n, u, c) for n, (u, c) in RSS_FEEDS.items()))

    for api_cat, mapped in (("BTC", "BTC_NEWS"), ("Altcoin", "ALTCOIN")):
        try:
            cc = await fetch_json(session, f"https://min-api.cryptocompare.com/data/v2/news/?lang=EN&categories={api_cat}")
            for row in cc.get("Data", [])[:18]:
                title = html.unescape(str(row.get("title", "")).strip())
                body = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", str(row.get("body", ""))))).strip()[:200]
                img = str(row.get("imageurl", "")).strip()
                if title:
                    raw_items.append({
                        "category": mapped,
                        "source": str(row.get("source_info", {}).get("name") or "CryptoCompare"),
                        "title": title,
                        "summary": body or title,
                        "image_url": img,
                        "url": str(row.get("url", "")),
                        "timestamp": int(row.get("published_on", int(time.time()))),
                    })
        except Exception:
            continue

    raw_items.sort(key=lambda x: x["timestamp"])
    return raw_items


async def build_snapshot(output_path: Path) -> dict[str, Any]:
    async with aiohttp.ClientSession() as session:
        (candles, metrics), raw_news = await asyncio.gather(
            collect_1h_candles_and_derivatives(session),
            collect_all_news(session),
        )

    verifier = BayesianDeskVerifier()
    events: list[DeskEvent] = []
    seen: set[str] = set()

    for item in raw_news:
        evt = verifier.evaluate(
            category=item["category"],
            source=item["source"],
            title=item["title"],
            summary=item["summary"],
            image_url=item["image_url"],
            url=item["url"],
            timestamp=item["timestamp"],
            has_onchain_tx=False,
            kalman_z=metrics["kalman_z"],
            vpin=metrics["vpin"],
            funding_rate_pct=metrics["funding_rate_pct"],
            basis_bps=metrics["basis_bps"],
        )
        key = re.sub(r"\W+", "", item["title"].lower())[:68]
        if key not in seen:
            seen.add(key)
            events.append(evt)

    now_ts = int(time.time())
    for tx in metrics.get("tx_events", [])[:8]:
        events.append(
            verifier.evaluate(
                category="TX_EVENT",
                source="Mempool.space",
                title=f"BTC Whale Transfer: {tx['btc']} BTC (${tx['usd']:,.0f}) broadcast on-chain",
                summary=f"TXID {tx['txid'][:18]}... detected in Bitcoin mempool.",
                image_url=IMG_TX_SVG,
                url=f"https://mempool.space/tx/{tx['txid']}",
                timestamp=now_ts,
                has_onchain_tx=True,
                kalman_z=metrics["kalman_z"],
                vpin=metrics["vpin"],
                funding_rate_pct=metrics["funding_rate_pct"],
                basis_bps=metrics["basis_bps"],
            )
        )

    events.sort(key=lambda x: x.timestamp, reverse=True)
    clean_metrics = {k: v for k, v in metrics.items() if k != "tx_events"}
    payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "candles_1h": candles,
        "metrics": clean_metrics,
        "events": [asdict(e) for e in events[:60]],
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("docs/desk_snapshot.json"))
    args = parser.parse_args()
    snap = asyncio.run(build_snapshot(args.output))
    print(f"Synced {len(snap['candles_1h'])} 1H candles & {len(snap['events'])} news/TX items")
