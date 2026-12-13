"""Cost per ticket and monthly business case: today (all human) vs the AI support desk.

Brief inputs: 180 agents, $350 per agent per month, 22,000 tickets/day, 30 days.
Everything else is an assumption, stated and adjustable in the Business Case tab.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass

# GPT-4o-mini list price, USD per 1M tokens (same through OpenRouter).
GPT4O_MINI_INPUT_PER_M = 0.15
GPT4O_MINI_OUTPUT_PER_M = 0.60


def llm_cost(tokens_in: int, tokens_out: int) -> float:
    return tokens_in / 1e6 * GPT4O_MINI_INPUT_PER_M + tokens_out / 1e6 * GPT4O_MINI_OUTPUT_PER_M


@dataclass
class Assumptions:
    # --- given in the brief ---
    agents_today: int = 180
    cost_per_agent_month: float = 350.0
    tickets_per_day: int = 22_000
    days_per_month: int = 30
    aht_today_min: float = 7.5
    refund_leakage_month: float = 130_000.0
    peak_multiplier: float = 3.0
    # --- our assumptions (defend these) ---
    productive_hours_per_agent_day: float = 7.0   # 8h shift minus breaks/training
    auto_resolve_rate: float = 0.60               # ~30% must go to a human by rule; rest is the auto ceiling
    copilot_aht_min: float = 3.0                  # target in brief; evidence pre-fetched, draft written
    leakage_reduction: float = 0.55               # rules + evidence checks + fraud routing
    llm_cost_per_ticket: float = 0.0006           # 2 GPT-4o-mini calls, ~2.4k in / 0.4k out tokens
    share_chat: float = 0.70
    share_whatsapp: float = 0.20
    share_voice: float = 0.10
    whatsapp_cost_per_ticket: float = 0.004       # Meta service conversations; mostly free in-window, some utility templates
    voice_minutes_per_call: float = 2.5
    voice_cost_per_min: float = 0.025             # telephony + streaming STT + TTS
    infra_month: float = 3_000.0                  # cloud, DB, queue, observability, 3x autoscale headroom
    platform_team_month: float = 6_000.0          # 2-3 engineers keep rules, prompts and integrations running
    build_cost_one_time: float = 60_000.0         # ~4 months, small team, incl. integrations
    amortise_months: int = 12


def tickets_month(a: Assumptions) -> int:
    return a.tickets_per_day * a.days_per_month


def today(a: Assumptions) -> dict:
    t = tickets_month(a)
    labour = a.agents_today * a.cost_per_agent_month
    hours_needed = a.tickets_per_day * a.aht_today_min / 60
    hours_available = a.agents_today * a.productive_hours_per_agent_day
    agents_to_meet_demand = math.ceil(hours_needed / a.productive_hours_per_agent_day)
    return {
        "tickets_month": t,
        "labour_month": labour,
        "labour_per_ticket": labour / t,
        "leakage_month": a.refund_leakage_month,
        "all_in_month": labour + a.refund_leakage_month,
        "all_in_per_ticket": (labour + a.refund_leakage_month) / t,
        "agent_hours_needed_day": hours_needed,
        "agent_hours_available_day": hours_available,
        "capacity_gap_ratio": hours_needed / hours_available,
        "agents_to_meet_demand": agents_to_meet_demand,
        "agents_to_meet_peak": math.ceil(agents_to_meet_demand * a.peak_multiplier),
    }


def future(a: Assumptions) -> dict:
    t = tickets_month(a)
    human_tickets_day = a.tickets_per_day * (1 - a.auto_resolve_rate)
    agents_needed = math.ceil(human_tickets_day * a.copilot_aht_min / 60 / a.productive_hours_per_agent_day)
    agents_peak = math.ceil(agents_needed * a.peak_multiplier)

    lines = {
        "Human agents (copilot)": agents_needed * a.cost_per_agent_month,
        "LLM (GPT-4o-mini)": t * a.llm_cost_per_ticket,
        "WhatsApp messaging": t * a.share_whatsapp * a.whatsapp_cost_per_ticket,
        "Voice (telephony+STT+TTS)": t * a.share_voice * a.voice_minutes_per_call * a.voice_cost_per_min,
        "Cloud infrastructure": a.infra_month,
        "Platform team": a.platform_team_month,
        "Build (amortised)": a.build_cost_one_time / a.amortise_months,
    }
    run_cost = sum(lines.values())
    leakage = a.refund_leakage_month * (1 - a.leakage_reduction)
    return {
        "tickets_month": t,
        "agents_needed": agents_needed,
        "agents_needed_peak": agents_peak,
        "cost_lines": lines,
        "run_month": run_cost,
        "run_per_ticket": run_cost / t,
        "llm_per_ticket": a.llm_cost_per_ticket,
        "leakage_month": leakage,
        "all_in_month": run_cost + leakage,
        "all_in_per_ticket": (run_cost + leakage) / t,
    }


def business_case(a: Assumptions) -> dict:
    b, f = today(a), future(a)
    saving = b["all_in_month"] - f["all_in_month"]
    # Payback on the one-time build: monthly saving excluding the amortisation line.
    saving_ex_build = saving + f["cost_lines"]["Build (amortised)"]
    payback = a.build_cost_one_time / saving_ex_build if saving_ex_build > 0 else float("inf")
    return {
        "today": b,
        "future": f,
        "monthly_saving": saving,
        "annual_saving": saving * 12,
        "payback_months": payback,
        "assumptions": asdict(a),
    }
