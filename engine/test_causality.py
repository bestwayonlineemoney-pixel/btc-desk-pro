from __future__ import annotations

import numpy as np

from quant_news_engine import (
    BayesianDeskVerifier,
    compute_causal_garman_klass_vol,
    compute_causal_vpin,
    run_kalman_filter_ohlc,
)


def test_strict_causality_and_stability() -> None:
    rng = np.random.default_rng(101)
    n = 240
    cutoff = 130

    ts = np.arange(n, dtype=np.float64) * 3600.0
    rets = rng.normal(0.0, 0.006, size=n)
    closes_base = 88_000.0 * np.exp(np.cumsum(rets))
    opens_base = np.roll(closes_base, 1)
    opens_base[0] = 88_000.0
    highs_base = np.maximum(opens_base, closes_base) * (1.0 + rng.uniform(0.001, 0.006, size=n))
    lows_base = np.minimum(opens_base, closes_base) * (1.0 - rng.uniform(0.001, 0.006, size=n))
    flow_base = rng.normal(0.0, 120_000.0, size=n)

    # Adversarial future shock strictly after cutoff
    closes_shock = closes_base.copy()
    closes_shock[cutoff:] *= 2.4
    opens_shock = opens_base.copy()
    opens_shock[cutoff:] *= 2.4
    highs_shock = highs_base.copy()
    highs_shock[cutoff:] *= 2.8
    lows_shock = lows_base.copy()
    lows_shock[cutoff:] *= 1.9
    flow_shock = flow_base.copy()
    flow_shock[cutoff:] = -9_000_000.0

    fair_a, vel_a, z_a = run_kalman_filter_ohlc(ts, closes_base)
    fair_b, vel_b, z_b = run_kalman_filter_ohlc(ts, closes_shock)

    gk_a = compute_causal_garman_klass_vol(opens_base, highs_base, lows_base, closes_base, window=24)
    gk_b = compute_causal_garman_klass_vol(opens_shock, highs_shock, lows_shock, closes_shock, window=24)

    vp_a = compute_causal_vpin(flow_base, bucket_usd=150_000.0, n_buckets=15)
    vp_b = compute_causal_vpin(flow_shock, bucket_usd=150_000.0, n_buckets=15)

    np.testing.assert_allclose(fair_a[:cutoff], fair_b[:cutoff], rtol=0.0, atol=0.0)
    np.testing.assert_allclose(vel_a[:cutoff], vel_b[:cutoff], rtol=0.0, atol=0.0)
    np.testing.assert_allclose(z_a[:cutoff], z_b[:cutoff], rtol=0.0, atol=0.0)
    np.testing.assert_allclose(gk_a[:cutoff], gk_b[:cutoff], rtol=0.0, atol=0.0)
    np.testing.assert_allclose(vp_a[:cutoff], vp_b[:cutoff], rtol=0.0, atol=0.0)

    # Edge guard against NaN / zero / inverted bars
    dirty_c = closes_base.copy()
    dirty_c[20] = np.nan
    dirty_c[40] = -5.0
    f_d, _, z_d = run_kalman_filter_ohlc(ts, dirty_c)
    assert np.all(np.isfinite(f_d)) and np.all(np.isfinite(z_d))

    # Multi-newsroom Bayesian corroboration test
    ver = BayesianDeskVerifier()
    e1 = ver.evaluate(
        category="BTC_NEWS",
        source="CryptoSlate",
        title="Bitcoin heads into Fed decision week as ETF inflows accelerate",
        summary="Spot Bitcoin ETFs record fresh institutional inflows ahead of FOMC.",
        image_url="https://cryptoslate.com/img.jpg",
        url="https://cryptoslate.com/a",
        timestamp=1_700_000_000,
        has_onchain_tx=False,
        kalman_z=1.2,
        vpin=0.35,
        funding_rate_pct=0.008,
        basis_bps=5.0,
    )
    e2 = ver.evaluate(
        category="BTC_NEWS",
        source="CoinDesk",
        title="Bitcoin ETF inflows accelerate ahead of Fed FOMC decision week",
        summary="Institutional Bitcoin ETF buying rises ahead of Fed rate decision.",
        image_url="https://coindesk.com/img.jpg",
        url="https://coindesk.com/b",
        timestamp=1_700_000_300,
        has_onchain_tx=False,
        kalman_z=1.2,
        vpin=0.35,
        funding_rate_pct=0.008,
        basis_bps=5.0,
    )
    assert e1.newsroom_count == 1
    assert e2.newsroom_count == 2
    assert e2.verified_prob > e1.verified_prob
    assert 1 <= e2.impact_score <= 10
    print("PASS: 1H Kalman + Garman-Klass + VPIN zero-lookahead & Bayesian corroboration verified.")


if __name__ == "__main__":
    test_strict_causality_and_stability()
