"""SPC charts and population rates: known values, rule behaviour and edge cases."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from insightpilot.core.config import RateTarget, SpcTarget
from insightpilot.core.periods import infer_freq, period_label
from insightpilot.stats.rates import (
    holm,
    poisson_ci,
    rate_estimates,
    rate_ratio_test,
    rate_tests,
)
from insightpilot.stats.spc import (
    Limits,
    run_spc,
    signal_rules,
    xmr_limits,
)

# --------------------------------------------------------------------------- SPC


def test_xmr_limits_match_hand_calculation() -> None:
    y = np.array([10.0, 12.0, 11.0, 13.0, 12.0])
    lim = xmr_limits(y)
    mr_bar = np.mean([2, 1, 2, 1])
    assert lim.centre == pytest.approx(11.6)
    assert lim.ucl == pytest.approx(11.6 + 2.66 * mr_bar, rel=1e-3)
    assert lim.lcl == pytest.approx(11.6 - 2.66 * mr_bar, rel=1e-3)


def test_xmr_lcl_floored_at_zero_for_counts() -> None:
    lim = xmr_limits(np.array([1.0, 9.0, 1.0, 9.0]))
    assert lim.lcl == 0.0
    assert xmr_limits(np.array([1.0, 9.0, 1.0, 9.0]), non_negative=False).lcl < 0


def test_xmr_needs_two_points() -> None:
    with pytest.raises(ValueError):
        xmr_limits(np.array([1.0]))


LIM = Limits(centre=100.0, sigma=10.0, lcl=70.0, ucl=130.0, n_baseline=20)


def _flags(y: list[float], rule: str) -> list[bool]:
    return [rule in r for r in signal_rules(np.array(y, dtype=float), LIM)]


def test_rule_outside_limits() -> None:
    assert _flags([100, 95, 140, 100, 60], "outside") == [False, False, True, False, True]


def test_rule_shift_needs_eight_in_a_row() -> None:
    assert not any(_flags([105] * 7 + [95], "shift"))
    hits = _flags([95] + [105] * 8 + [95], "shift")
    assert hits == [False] + [True] * 8 + [False]


def test_rule_trend_needs_six_rising_points() -> None:
    assert not any(_flags([100, 101, 102, 103, 104, 103], "trend"))
    assert _flags([100, 101, 102, 103, 104, 105, 99], "trend") == [True] * 6 + [False]
    assert all(_flags([110, 109, 108, 107, 106, 105], "trend"))


def test_rule_two_of_three_beyond_two_sigma_same_side() -> None:
    assert _flags([100, 125, 100, 125, 100], "two_of_three") == [False, True, False, True, False]
    assert not any(_flags([125, 100, 75], "two_of_three"))


def test_rule_hugging() -> None:
    assert all(_flags([100.0 + (i % 3) for i in range(15)], "hugging"))
    assert not any(_flags([100.0] * 14, "hugging"))


def _target(**kw: object) -> SpcTarget:
    base = {"id": "t", "label": "T", "sql": "select 1", "unit": "cases"}
    return SpcTarget.model_validate({**base, **kw})


def test_run_spc_baseline_window_and_untested_history() -> None:
    rng = np.random.default_rng(0)
    ds = pd.date_range("2015-01-01", periods=40, freq="MS")
    y = 100 + rng.normal(0, 3, 40)
    y[-1] = 160  # special cause
    frame = pd.DataFrame({"series_id": "A", "ds": ds, "y": y})
    out = run_spc(_target(baseline_start="2016-01-01", baseline_points=12), frame)
    assert len(out) == 40
    assert not out.loc[out["ds"] < "2016-01-01", "tested"].any()
    assert out["in_baseline"].sum() == 12
    assert out.iloc[-1]["signal"] and "outside" in out.iloc[-1]["rules"]
    assert "special cause" in out.iloc[-1]["explanation"]
    assert out["ucl"].nunique() == 1


def test_run_spc_direction_wording_and_short_series() -> None:
    ds = pd.date_range("2020-01-01", periods=12, freq="QS")
    y = [50.0, 52, 49, 51, 50, 48, 52, 51, 50, 49, 51, 90]
    frame = pd.DataFrame({"series_id": "B", "ds": ds, "y": y})
    out = run_spc(_target(higher_is_better=False), frame)
    assert "unfavourable" in out.iloc[-1]["explanation"]
    assert "Oct–Dec 2022" in out.iloc[-1]["explanation"]
    short = run_spc(_target(), frame.head(5))
    assert short.empty


def test_period_labels() -> None:
    assert infer_freq(pd.Series(pd.date_range("2020-01-01", periods=6, freq="QS"))) == "QS"
    assert infer_freq(pd.Series(pd.date_range("2020-01-01", periods=6, freq="MS"))) == "MS"
    assert infer_freq(pd.Series(pd.to_datetime(["2020-01-05"]))) == "D"
    assert period_label("2024-10-01", "QS") == "Oct–Dec 2024"
    assert period_label("2024-11-01", "QS") == "Nov 2024–Jan 2025"
    assert period_label("2024-10-01", "MS") == "Oct 2024"
    assert period_label("2024-10-07", "D") == "07 Oct 2024"


def test_run_spc_requires_columns() -> None:
    with pytest.raises(ValueError, match="series_id"):
        run_spc(_target(), pd.DataFrame({"ds": [], "y": []}))


# --------------------------------------------------------------------------- rates


def test_poisson_ci_known_values() -> None:
    assert poisson_ci(0) == (0.0, pytest.approx(3.6889, abs=1e-4))
    lo, hi = poisson_ci(10)
    assert lo == pytest.approx(4.7954, abs=1e-4)
    assert hi == pytest.approx(18.3904, abs=1e-4)


def test_rate_ratio_test_equal_and_different_rates() -> None:
    rr, lo, hi, p = rate_ratio_test(100, 1000, 100, 1000)
    assert rr == pytest.approx(1.0)
    assert lo < 1 < hi
    assert p == pytest.approx(1.0)
    rr, lo, hi, p = rate_ratio_test(200, 1000, 100, 1000)
    assert rr == pytest.approx(2.0)
    assert 1 < lo < 2 < hi
    assert p < 1e-6


def test_rate_ratio_test_edge_cases() -> None:
    rr, *_, p = rate_ratio_test(0, 10, 0, 10)
    assert np.isnan(rr) and p == 1.0
    assert rate_ratio_test(5, 10, 0, 10)[0] == float("inf")
    with pytest.raises(ValueError):
        rate_ratio_test(1, 0, 1, 10)


def test_holm_adjustment() -> None:
    assert holm(np.array([0.01, 0.04, 0.03])).tolist() == pytest.approx([0.03, 0.06, 0.06])
    assert holm(np.array([])).size == 0
    assert holm(np.array([0.9, 0.8])).max() <= 1.0


def _rate_target() -> RateTarget:
    return RateTarget(
        id="r",
        label="R",
        sql="select 1",
        reference_group="All",
        rest_label="the rest",
        caveat="",
    )


RATE_FRAME = pd.DataFrame(
    {
        "period": [2023, 2023, 2023, 2024, 2024, 2024],
        "group_name": ["All", "A", "B", "All", "A", "B"],
        "events": [300, 200, 100, 330, 200, 130],
        "population": [200_000, 100_000, 100_000, 200_000, 100_000, 100_000],
    }
)


def test_rate_estimates_cover_rates() -> None:
    est = rate_estimates(_rate_target(), RATE_FRAME)
    a = est[(est["group_name"] == "A") & (est["period"] == "2023")].iloc[0]
    assert a["rate"] == pytest.approx(200.0)
    assert a["rate_lo"] < 200 < a["rate_hi"]
    assert est["is_reference"].sum() == 2
    assert set(est["subset"]) == {"All"}


def test_rate_tests_vs_rest_and_previous() -> None:
    tests = rate_tests(_rate_target(), RATE_FRAME)
    a = tests[(tests["comparison"] == "vs_rest") & (tests["group_name"] == "A")]
    a23 = a[a["period"] == "2023"].iloc[0]
    assert a23["compare_events"] == 100 and a23["compare_population"] == 100_000
    assert a23["rate_ratio"] == pytest.approx(2.0)
    assert a23["significant"]
    prev = tests[(tests["comparison"] == "vs_previous") & (tests["group_name"] == "A")]
    assert len(prev) == 1 and prev.iloc[0]["rate_ratio"] == pytest.approx(1.0)
    assert not prev.iloc[0]["significant"]
    assert "no significant difference" in prev.iloc[0]["explanation"]
    assert (tests["p_adjusted"] >= tests["p_value"]).all()


def test_rate_inputs_validated_and_empty() -> None:
    with pytest.raises(ValueError, match="population"):
        rate_estimates(_rate_target(), pd.DataFrame({"period": [1], "group_name": ["x"]}))
    empty = RATE_FRAME.assign(population=0)
    assert rate_estimates(_rate_target(), empty).empty
    assert rate_tests(_rate_target(), empty).empty


def test_rate_explanations_name_the_subset_when_there_are_several() -> None:
    two = pd.concat([RATE_FRAME.assign(subset="X"), RATE_FRAME.assign(subset="Y")])
    tests = rate_tests(_rate_target(), two)
    assert tests["explanation"].str.contains(r"A \(X\) 2023").any()
    single = rate_tests(_rate_target(), RATE_FRAME)
    assert not single["explanation"].str.contains(r"\(All\)").any()
