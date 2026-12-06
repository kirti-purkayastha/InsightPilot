"""Statistics: SPC control charts and population rates with significance tests."""

from __future__ import annotations

import streamlit as st

from common import current_domain, download_csv, friendly_errors, page_header, service
from insightpilot.core.periods import infer_freq, period_label
from insightpilot.core.registry import get_domain
from insightpilot.stats.spc import RULE_TEXT

domain = current_domain()
cfg = get_domain(domain).config
page_header(
    "Statistics",
    "Control charts separate signal from noise; population rates put counts on a per-person "
    "basis and test whether differences are larger than chance.",
)

if not cfg.spc and not cfg.rates:
    st.info(
        f"The **{cfg.title}** domain has no control charts or population rates configured. "
        "Switch domain in the sidebar, or add `spc:` / `rates:` to the domain's config.yaml.",
        icon="ℹ️",
    )
    st.stop()

labels = [("Control charts (SPC)", cfg.spc), ("Rates & significance", cfg.rates)]
tab_iter = iter(st.tabs([label for label, items in labels if items]))

if cfg.spc:
    with next(tab_iter), friendly_errors("control charts"):
        from insightpilot.ui.figures import spc_figure

        svc = service(domain)
        targets = {t.id: t for t in cfg.spc}
        c1, c2 = st.columns([2, 1])
        target_id = c1.selectbox("Chart", list(targets), format_func=lambda t: targets[t].label)
        target = targets[target_id]
        series_ids = svc.spc_series_ids(target_id)
        if not series_ids:
            st.warning("No points for this chart yet; run the pipeline.", icon="⚠️")
            st.stop()
        series_id = c2.selectbox("Series", series_ids)
        points = svc.spc_chart(target_id, series_id)
        tested = points[points["tested"]]
        signals = points[points["signal"]]
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Centre line", f"{tested['centre'].iloc[0]:,.1f}", border=True)
        m2.metric("Lower limit", f"{tested['lcl'].iloc[0]:,.1f}", border=True)
        m3.metric("Upper limit", f"{tested['ucl'].iloc[0]:,.1f}", border=True)
        m4.metric("Points with a signal", f"{len(signals)} of {len(tested)}", border=True)
        st.plotly_chart(
            spc_figure(points, f"{target.label}: {series_id}", target.unit),
            use_container_width=True,
        )
        base = points[points["in_baseline"]]
        freq = infer_freq(points["ds"])
        first, last = period_label(base["ds"].min(), freq), period_label(base["ds"].max(), freq)
        st.caption(
            f"XmR chart. Limits are the mean ± 3 sigma of the {len(base)} baseline points "
            f"({first} to {last}); sigma is estimated from "
            "the average moving range. " + (target.help or "")
        )
        if signals.empty:
            st.success(
                "No special-cause signals: the variation is consistent with the baseline.",
                icon="✅",
            )
        else:
            st.markdown("**Special-cause signals**")
            shown = signals.assign(period=[period_label(d, freq) for d in signals["ds"]])
            st.dataframe(
                shown[["period", "y", "rules", "explanation"]],
                hide_index=True,
                use_container_width=True,
                column_config={"period": "Period", "y": "Value", "rules": "Rules"},
            )
        with st.expander("How to read a control chart"):
            st.markdown(
                "Common-cause variation is the noise every process has; a **special cause** is "
                "a signal that something changed. A point is flagged when it is part of any of "
                "these patterns:\n\n"
                + "\n".join(f"- **{k}**: {v}" for k, v in RULE_TEXT.items())
                + "\n\nA signal says *when* to look, not *why*. Limits come from a baseline "
                "period; if the process has genuinely changed, set a new baseline."
            )
        download_csv(points, f"spc_{target_id}_{series_id}", key="spc")

if cfg.rates:
    with next(tab_iter), friendly_errors("rates"):
        from insightpilot.ui.figures import rate_figure, rate_trend_figure

        svc = service(domain)
        rtargets = {t.id: t for t in cfg.rates}
        c1, c2, c3 = st.columns([2, 1.3, 1])
        rate_id = c1.selectbox("Rate", list(rtargets), format_func=lambda t: rtargets[t].label)
        rt = rtargets[rate_id]
        est = svc.rate_estimates(rate_id)
        tests = svc.rate_tests(rate_id)
        if est.empty:
            st.warning("No rates computed yet; run the pipeline.", icon="⚠️")
            st.stop()
        subsets = list(dict.fromkeys(est["subset"]))
        subset = c2.selectbox("Subset", subsets) if len(subsets) > 1 else subsets[0]
        est = est[est["subset"] == subset]
        periods = sorted(est["period"].unique())
        period = c3.selectbox(rt.period_label, periods, index=len(periods) - 1)
        st.plotly_chart(
            rate_figure(
                est[est["period"] == period],
                f"{rt.label}, {period}",
                rt.unit,
                rt.reference_group,
            ),
            use_container_width=True,
        )
        t = tests[(tests["subset"] == subset) & (tests["period"] == period)]
        st.markdown(f"**Each {rt.group_label.lower()} vs {rt.rest_label}, {period}**")
        vs_rest = t[t["comparison"] == "vs_rest"]
        if vs_rest.empty:
            st.caption("No comparisons for this selection.")
        for _, row in vs_rest.iterrows():
            icon = "●" if row["significant"] else "○"
            st.markdown(f"{icon} {row['explanation']}")
        vs_prev = t[t["comparison"] == "vs_previous"]
        if not vs_prev.empty:
            st.markdown(f"**Change from the previous {rt.period_label.lower()}**")
            for _, row in vs_prev.iterrows():
                icon = "●" if row["significant"] else "○"
                st.markdown(f"{icon} {row['explanation']}")
        st.caption(
            "● significant, ○ not significant (Holm-adjusted p < 0.05). Intervals are exact "
            "Poisson intervals; tests are exact conditional rate-ratio tests. With large counts "
            "even small differences are significant, so read the rate ratio and its interval. "
            "Real service counts vary more than Poisson, so treat intervals as a lower bound "
            "on the uncertainty. " + rt.caveat
        )
        st.plotly_chart(
            rate_trend_figure(est, f"{rt.label} over time", rt.unit),
            use_container_width=True,
        )
        with st.expander("All estimates and tests"):
            st.dataframe(est, hide_index=True, use_container_width=True)
            st.dataframe(
                tests[tests["subset"] == subset], hide_index=True, use_container_width=True
            )
        download_csv(est, f"rates_{rate_id}", key="rates")
