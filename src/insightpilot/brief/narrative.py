"""The brief's summary paragraph: written by an LLM from the fact sheet, or by a template.

The template is deterministic and states only computed facts; the LLM version is told to
use only the fact sheet and is discarded (template used) if it fails."""

from __future__ import annotations

from insightpilot.brief.facts import BriefFacts
from insightpilot.llm.client import LLMClient, LLMError

BRIEF_SYSTEM = """You write the summary of an executive analytics brief.
- 4 to 6 short bullet points in Markdown ("- " prefix), most important first.
- Use ONLY facts and numbers from the fact sheet; copy numbers exactly; no speculation
  about causes, no recommendations, no outside knowledge.
- Mention forecast uncertainty (the 80% interval) when you cite a forecast.
- Plain English for a non-technical reader."""


def template_summary(facts: BriefFacts) -> list[str]:
    """Deterministic bullets built from the facts."""
    bullets = []
    for k in facts.kpis[:4]:
        delta = f", {k.delta} {k.spec.delta_label}" if k.delta else ""
        when = f" ({k.as_of})" if k.as_of else ""
        bullets.append(f"**{k.spec.label}**{when}: {k.value}{delta}.")
    for f in facts.forecasts[:2]:
        who = "the naive baseline (no model beat it)" if f.baseline_won else f.model
        bullets.append(
            f"**{f.label}** is forecast at {f.next_value} for {f.next_ds} "
            f"(80% interval {f.lo80} to {f.hi80}), using {who}; last actual {f.last_actual} "
            f"in {f.last_ds}."
        )
    n = len(facts.anomalies)
    if n:
        strongest = facts.anomalies["score"].abs().sort_values(ascending=False).index[0]
        top = facts.anomalies.loc[strongest]
        noun = "series has" if n == 1 else "series have"
        bullets.append(f"**{n} {noun} recent anomalies**; strongest: {top['explanation']}")
    else:
        bullets.append("**No recent anomalies** were flagged.")
    if facts.spc_configured:
        n_sig = len(facts.spc_signals)
        if n_sig:
            first = facts.spc_signals.iloc[0]
            noun = "series shows" if n_sig == 1 else "series show"
            bullets.append(
                f"**Control charts: {n_sig} {noun} a special-cause signal** in the latest "
                f"periods; e.g. {first['chart'].lower()}: {first['explanation']}"
            )
        else:
            bullets.append("**Control charts:** no special-cause signals in the latest periods.")
    return bullets


def llm_summary(facts: BriefFacts, llm: LLMClient) -> list[str] | None:
    """LLM bullets, or None if no model is available or the call fails."""
    if not llm.available:
        return None
    messages = [
        {"role": "system", "content": BRIEF_SYSTEM},
        {
            "role": "user",
            "content": f"Brief: {facts.title}\n\nFact sheet:\n{facts.as_prompt_text()}",
        },
    ]
    try:
        text = llm.complete(messages, max_tokens=500).text
    except LLMError:
        return None
    bullets = [
        ln.strip()[2:].strip() for ln in text.splitlines() if ln.strip().startswith(("- ", "* "))
    ]
    return bullets or None


def summary(facts: BriefFacts, llm: LLMClient | None) -> tuple[list[str], str]:
    """Bullets and their source ("ai" or "template")."""
    if llm is not None and (bullets := llm_summary(facts, llm)):
        return bullets, "ai"
    return template_summary(facts), "template"
