"""FreshKart AI Support Desk - L1 architecture POC (Streamlit).

Run:  streamlit run app.py
"""
from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from freshkart import audit, llm, mock_systems, pipeline, policy
from freshkart.cost_model import Assumptions, business_case
from freshkart.presets import PRESETS

st.set_page_config(page_title="FreshKart AI Support Desk", page_icon="🛒", layout="wide")

OUTCOME_STYLE = {
    "AUTO_RESOLVE": ("✅", "green", "Auto-resolved"),
    "HUMAN_COPILOT": ("🧑‍💼", "orange", "Human + copilot"),
    "FOOD_SAFETY_ALERT": ("🚨", "red", "Food-safety alert + human"),
}
STEP_ICON = {"ok": "🟢", "fallback": "🟡", "human": "🟠", "alert": "🔴"}

# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.title("🛒 FreshKart")
    st.caption("AI Support Desk · L1 architecture POC · 'now' = 12 Oct 2026, 19:30")
    s = llm.status()
    st.subheader("Language model")
    st.write(f"**{s.model}** via `{s.provider}`")
    if s.available:
        st.success("Available")
    else:
        st.warning(f"Unavailable: {s.reason}\n\nUsing keyword understanding + template replies (same rules, same decisions).")
    use_llm = st.toggle("Use GPT-4o-mini", value=True, help="Off = rule/keyword fallback only")
    if st.button("Retry model connection"):
        llm.reset()
        st.rerun()
    st.divider()
    st.subheader("Demo tools")
    if st.button("Run all 11 preset tickets"):
        with st.spinner("Running presets..."):
            res = []
            for p in PRESETS:
                r = pipeline.handle_ticket(p["text"], p["order_id"], p["channel"], use_llm=use_llm)
                res.append({"ticket": p["label"], "expected": p["expect"], "got": r.decision.outcome,
                            "reason": r.decision.reason_code, "pass": "✅" if r.decision.outcome == p["expect"] else "❌",
                            "ack_ms": r.ack_ms, "llm_$": round(r.llm_cost, 5)})
            st.session_state["selftest"] = pd.DataFrame(res)
    if st.button("Clear audit log"):
        audit.clear()
        st.session_state.pop("last", None)
        st.rerun()

st.title("FreshKart AI Support Desk")
st.caption("Customer ticket → instant ack → PII redaction → GPT-4o-mini understanding → system lookups → "
           "deterministic policy → reply in the customer's language → audit log")

if "selftest" in st.session_state:
    df = st.session_state["selftest"]
    passed = (df["pass"] == "✅").sum()
    with st.expander(f"Preset self-test: {passed}/{len(df)} matched the expected outcome", expanded=True):
        st.dataframe(df, hide_index=True, use_container_width=True)

tab_desk, tab_ops, tab_arch, tab_biz = st.tabs(["💬 Support Desk", "📋 Ops Console", "🏗️ Architecture", "💰 Business Case"])

# ------------------------------------------------------------------ support desk
with tab_desk:
    left, right = st.columns([2, 3], gap="large")
    orders = mock_systems.list_orders()
    order_labels = {r.order_id: f"{r.order_id} · {r.name} · {r.status.replace('_', ' ')} · {r.city}"
                    for r in orders.itertuples()}

    with left:
        st.subheader("New ticket")
        preset_names = ["✍️ Write my own"] + [p["label"] for p in PRESETS]
        choice = st.selectbox("Preset scenario", preset_names, index=4)
        preset = next((p for p in PRESETS if p["label"] == choice), None)
        channel = st.radio("Channel", pipeline.CHANNELS, horizontal=True,
                           index=pipeline.CHANNELS.index(preset["channel"]) if preset else 0)
        ids = list(order_labels)
        order_id = st.selectbox("Customer / order", ids, format_func=order_labels.get,
                                index=ids.index(preset["order_id"]) if preset else 0)
        text = st.text_area("Customer message" + (" (voice transcript)" if channel.startswith("Voice") else ""),
                            value=preset["text"] if preset else "", height=120, key=f"txt_{choice}")
        if preset:
            st.caption(f"Expected by policy: **{preset['expect']}** ({preset['expect_code']})")
        if st.button("Send ticket", type="primary", disabled=not text.strip()):
            with st.spinner("Handling ticket..."):
                st.session_state["last"] = pipeline.handle_ticket(text, order_id, channel, use_llm=use_llm)
                st.session_state["last_text"] = text

        with st.expander("Order data the agent used to look up by hand"):
            ctx = mock_systems.fetch_context(order_id)
            st.dataframe(pd.DataFrame(ctx.items)[["item_name", "category", "qty", "line_total", "batch_id", "pick_scan"]],
                         hide_index=True, use_container_width=True)

    with right:
        r: pipeline.TicketResult | None = st.session_state.get("last")
        if r is None:
            st.info("Pick a preset or write a ticket, then press **Send ticket**.")
        else:
            icon, color, label = OUTCOME_STYLE[r.decision.outcome]
            st.subheader(f"Ticket {r.ticket_id}")
            with st.chat_message("user", avatar="🙋"):
                st.caption(r.channel)
                st.write(st.session_state.get("last_text", ""))
                st.caption("Redacted text sent onward:")
                st.code(r.redacted_text, language=None, wrap_lines=True)
            with st.chat_message("assistant", avatar="⚡"):
                st.caption(f"Instant acknowledgement · {r.ack_ms} ms (SLA 3,000 ms)")
                st.write(r.ack)
            with st.chat_message("assistant", avatar="🛒"):
                st.caption(f"Resolution · {r.reply_mode}")
                st.write(r.reply)

            st.markdown(f"#### :{color}[{icon} {label}]  ·  `{r.decision.reason_code}`")
            st.write(f"**Why:** {r.decision.reason_text}")
            st.write(f"**Action:** {r.decision.action}")
            if r.decision.alert:
                a = r.decision.alert
                st.error(f"**Batch alert {a['batch_id']}** · {a['item_name']} · expiry {a['expiry_date']} · "
                         f"{a['units_on_shelf']} units on shelves in {', '.join(a['dark_stores'])}  \n{a['action']}")

            m = st.columns(5)
            m[0].metric("First reply", f"{r.ack_ms} ms", "within SLA" if r.ack_within_sla else "SLA missed",
                        delta_color="normal" if r.ack_within_sla else "inverse")
            m[1].metric("Total handling", f"{r.total_ms/1000:.1f} s")
            m[2].metric("Tokens", f"{r.tokens_in + r.tokens_out:,}")
            m[3].metric("LLM cost", f"${r.llm_cost:.5f}", "< 2¢ budget" if r.within_budget else "over budget")
            m[4].metric("Understanding", "GPT-4o-mini" if r.understanding_mode.startswith("llm") else "Fallback")
            if r.llm_errors:
                st.caption("Model notes: " + " | ".join(e[:140] for e in r.llm_errors))

            st.markdown("##### Pipeline trace")
            for stp in r.steps:
                with st.expander(f"{STEP_ICON[stp.status]} {stp.n}. {stp.name} · {stp.ms} ms",
                                 expanded=stp.n in (4, 6)):
                    st.json(stp.detail, expanded=True)

# ------------------------------------------------------------------ ops console
with tab_ops:
    t = audit.tickets()
    if t.empty:
        st.info("No tickets yet. Send some from the Support Desk tab, or use **Run all 11 preset tickets** in the sidebar.")
    else:
        k = st.columns(6)
        k[0].metric("Tickets", len(t))
        k[1].metric("Auto-resolved", f"{(t.outcome == 'AUTO_RESOLVE').mean():.0%}")
        k[2].metric("To humans", f"{(t.outcome != 'AUTO_RESOLVE').mean():.0%}")
        k[3].metric("Food-safety alerts", int((t.outcome == "FOOD_SAFETY_ALERT").sum()))
        k[4].metric("Avg LLM $/ticket", f"${t.llm_cost.mean():.5f}")
        k[5].metric("p95 first reply", f"{t.ack_ms.quantile(0.95):.0f} ms")

        st.markdown("##### Human queue (copilot view)")
        q = t[t.outcome != "AUTO_RESOLVE"][["ticket_id", "outcome", "reason_code", "order_id", "language", "sentiment",
                                             "summary", "reason_text", "action"]]
        st.dataframe(q, hide_index=True, use_container_width=True)

        al = audit.alerts()
        if not al.empty:
            st.markdown("##### 🚨 Food-safety batch alerts")
            st.dataframe(al[["created_at", "batch_id", "item_name", "expiry_date", "batch_expired", "units_on_shelf",
                             "dark_stores", "action", "status"]], hide_index=True, use_container_width=True)

        st.markdown("##### Audit log: every decision and why")
        f = st.multiselect("Outcome", sorted(t.outcome.unique()), default=sorted(t.outcome.unique()))
        cols = ["created_at", "ticket_id", "channel", "order_id", "language", "intent", "confidence", "outcome",
                "reason_code", "reason_text", "rules_fired", "refund_amount", "coupon_amount", "policy_version",
                "understanding_mode", "reply_mode", "tokens_in", "tokens_out", "llm_cost", "ack_ms", "total_ms",
                "pii_redacted", "redacted_text"]
        st.dataframe(t[t.outcome.isin(f)][cols], hide_index=True, use_container_width=True)

    st.markdown(f"##### Policy rules · version `{policy.POLICY_VERSION}`")
    st.dataframe(pd.DataFrame(policy.RULES, columns=["rule", "what it does"]), hide_index=True, use_container_width=True)

# ------------------------------------------------------------------ architecture
with tab_arch:
    st.subheader("L1 architecture: how a ticket is handled")
    dot = """
digraph G {
  rankdir=LR; bgcolor="transparent"; nodesep=0.35; ranksep=0.45;
  node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=11, color="#94a3b8", fillcolor="#f8fafc"];
  edge [color="#64748b", fontname="Helvetica", fontsize=9];

  subgraph cluster_ch { label="1. Channels"; style="rounded,dashed"; color="#94a3b8"; fontname="Helvetica";
    chat [label="In-app chat"]; wa [label="WhatsApp\\nBusiness API"]; voice [label="Voice / IVR\\n+ streaming STT / TTS"]; }

  gw   [label="2. Gateway + instant ack\\ntemplate, < 3 s, no LLM\\nqueue + autoscale (3x peaks)", fillcolor="#e0f2fe"];
  pii  [label="3. PII redaction\\nname, phone, email,\\ncard, UPI, address -> tokens", fillcolor="#fef9c3"];
  nlu  [label="4. Understand\\nGPT-4o-mini (OpenRouter)\\nlanguage, intent, items,\\nsentiment -> JSON", fillcolor="#ede9fe"];
  fb   [label="Keyword fallback\\n(LLM down / no credit)", fillcolor="#f1f5f9", fontsize=9];

  subgraph cluster_sys { label="5. Context fetch (tools, not the model)"; style="rounded,dashed"; color="#94a3b8"; fontname="Helvetica";
    oms [label="Order system"]; wms [label="Warehouse\\nbatch + expiry"]; crm [label="Customer DB\\nhistory + fraud score"];
    rid [label="Rider app\\nGPS, ETA"]; pay [label="Payment gateway"]; }

  pol  [label="6. Decision engine\\ndeterministic rules\\nversioned policy\\nLLM never approves refunds", fillcolor="#dcfce7", penwidth=2];

  auto [label="AUTO-RESOLVE\\nWISMO, refund status,\\nsmall item refund <= $12", fillcolor="#bbf7d0"];
  hum  [label="HUMAN + COPILOT\\nbaby, > $12, fraud,\\npayment dispute, rider\\nsummary + evidence + suggestion", fillcolor="#fed7aa"];
  fs   [label="FOOD-SAFETY ALERT\\nblock batch, pull stock,\\nnotify QA + specialist", fillcolor="#fecaca"];

  rep  [label="7. Reply writer\\nGPT-4o-mini, customer's language\\nPII re-filled locally", fillcolor="#ede9fe"];
  aud  [label="8. Audit log + Ops console\\nreason code, rules fired,\\npolicy version, cost, latency", fillcolor="#e2e8f0"];
  cust [label="Customer", shape=ellipse, fillcolor="#ffffff"];

  {chat wa voice} -> gw;
  gw -> cust [label="ack", style=dashed];
  gw -> pii -> nlu -> pol;
  nlu -> fb [style=dotted, arrowhead=none];
  pol -> {oms wms crm rid pay} [dir=back, style=dashed, label=""];
  pol -> auto; pol -> hum; pol -> fs;
  fs -> hum [style=dashed];
  {auto hum} -> rep -> cust;
  pol -> aud; fs -> aud; hum -> aud [style=dashed, label="agent overrides"];
  aud -> pol [style=dotted, label="tune policy"];
}
"""
    st.graphviz_chart(dot, use_container_width=True)
    c1, c2, c3 = st.columns(3)
    c1.markdown("**Why the model doesn't decide**\n\nThe model only reads and writes text. Refunds, escalations "
                "and alerts come from versioned rules, so the same case always gets the same outcome with a reason "
                "code. That fixes low consistency and stops wrong approvals that leak money.")
    c2.markdown("**How the rules are enforced**\n\n• First reply < 3 s: an acknowledgement template goes out before any model call  \n"
                "• LLM < 2¢: 2 small GPT-4o-mini calls (≈ $0.0005)  \n• PII: redacted before the model  \n"
                "• Human-only cases: rules R1–R6 always route to a person  \n• Explainability: an audit row for every decision")
    c3.markdown("**The August incident, replayed**\n\nExpired baby formula → rule R1 checks the batch expiry from the warehouse system "
                "→ a batch alert lists all units still on shelves and which dark stores → stock is pulled → a specialist calls "
                "the customer. No automatic $3.40 refund. Try the preset in the Support Desk tab.")

# ------------------------------------------------------------------ business case
with tab_biz:
    st.subheader("Cost per ticket and monthly business case")
    st.caption("Brief inputs: 180 agents × $350/month, 22,000 tickets/day, 30 days, AHT 7.5 min, $130k/month refund leakage. "
               "Everything else is an assumption; move the sliders.")
    d = Assumptions()
    t = audit.tickets()
    measured = t[t.understanding_mode.str.startswith("llm")] if not t.empty else t
    with st.expander("Assumptions", expanded=True):
        a1, a2, a3 = st.columns(3)
        auto = a1.slider("Auto-resolve rate", 0.30, 0.80, d.auto_resolve_rate, 0.05)
        aht = a1.slider("Copilot handling time (min)", 1.5, 7.5, d.copilot_aht_min, 0.5)
        leak = a1.slider("Refund-leakage reduction", 0.0, 0.9, d.leakage_reduction, 0.05)
        llm_default = float(measured.llm_cost.mean()) if len(measured) else d.llm_cost_per_ticket
        llm_c = a2.number_input("LLM $/ticket" + (" (measured from audit log)" if len(measured) else " (estimate)"),
                                0.0, 0.02, round(llm_default, 5), 0.0001, format="%.5f")
        wa = a2.slider("WhatsApp share", 0.0, 0.6, d.share_whatsapp, 0.05)
        voice = a2.slider("Voice share", 0.0, 0.4, d.share_voice, 0.05)
        vmin = a2.slider("Voice $/min (telephony+STT+TTS)", 0.005, 0.06, d.voice_cost_per_min, 0.005)
        infra = a3.number_input("Cloud infra $/month", 0, 50_000, int(d.infra_month), 500)
        team = a3.number_input("Platform team $/month", 0, 50_000, int(d.platform_team_month), 500)
        build = a3.number_input("One-time build $", 0, 500_000, int(d.build_cost_one_time), 5_000)
    a = Assumptions(auto_resolve_rate=auto, copilot_aht_min=aht, leakage_reduction=leak, llm_cost_per_ticket=llm_c,
                    share_whatsapp=wa, share_voice=voice, share_chat=max(0.0, 1 - wa - voice), voice_cost_per_min=vmin,
                    infra_month=infra, platform_team_month=team, build_cost_one_time=build)
    bc = business_case(a)
    b, f = bc["today"], bc["future"]

    k = st.columns(5)
    k[0].metric("Human $/ticket today", f"${b['labour_per_ticket']:.3f}", help="$63,000 / 660,000 tickets")
    k[1].metric("All-in $/ticket today", f"${b['all_in_per_ticket']:.3f}", help="incl. refund leakage")
    k[2].metric("All-in $/ticket with AI desk", f"${f['all_in_per_ticket']:.3f}",
                f"{f['all_in_per_ticket']/b['all_in_per_ticket']-1:.0%}", delta_color="inverse")
    k[3].metric("Monthly saving", f"${bc['monthly_saving']:,.0f}")
    k[4].metric("Build payback", f"{bc['payback_months']:.1f} months" if bc["payback_months"] != float("inf") else "never")

    st.warning(f"**Capacity gap today:** {b['agent_hours_needed_day']:,.0f} agent-hours of work a day vs "
               f"{b['agent_hours_available_day']:,.0f} available ({b['capacity_gap_ratio']:.1f}×). Meeting demand would need "
               f"~{b['agents_to_meet_demand']} agents, or ~{b['agents_to_meet_peak']} on Diwali/monsoon days. "
               f"With the AI desk: **{f['agents_needed']} agents** normally, {f['agents_needed_peak']} at 3× peak.")

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("##### A month: today vs with AI desk")
        month = pd.DataFrame({
            "Today": {"People": b["labour_month"], "Technology": 0.0, "Refund leakage": b["leakage_month"]},
            "With AI desk": {"People": f["cost_lines"]["Human agents (copilot)"],
                             "Technology": f["run_month"] - f["cost_lines"]["Human agents (copilot)"],
                             "Refund leakage": f["leakage_month"]},
        })
        st.bar_chart(month.T, horizontal=True, stack=True)
        tbl = month.copy()
        tbl.loc["Total"] = tbl.sum()
        st.dataframe(tbl.map(lambda v: f"${v:,.0f}"), use_container_width=True)
    with c2:
        st.markdown("##### AI desk monthly run cost, line by line")
        lines = pd.DataFrame([(k_, v, v / f["tickets_month"]) for k_, v in f["cost_lines"].items()],
                             columns=["cost line", "$ / month", "$ / ticket"])
        lines.loc[len(lines)] = ["Total run cost", f["run_month"], f["run_per_ticket"]]
        st.dataframe(lines.style.format({"$ / month": "${:,.0f}", "$ / ticket": "${:.4f}"}),
                     hide_index=True, use_container_width=True)
        st.caption(f"LLM spend: ${a.llm_cost_per_ticket:.5f}/ticket vs the 2¢ cap "
                   f"({a.llm_cost_per_ticket/0.02:.1%} of budget). GPT-4o-mini: $0.15 per 1M input tokens, $0.60 per 1M output tokens.")

    st.markdown("##### Sensitivity: monthly saving ($k) by auto-resolve rate × leakage reduction")
    grid = {}
    for lr in (0.2, 0.4, 0.55, 0.7):
        grid[f"leak -{lr:.0%}"] = {f"auto {ar:.0%}": business_case(Assumptions(**{**bc["assumptions"], "auto_resolve_rate": ar,
                                                                               "leakage_reduction": lr}))["monthly_saving"] / 1000
                                  for ar in (0.4, 0.5, 0.6, 0.7)}
    st.dataframe(pd.DataFrame(grid).round(0), use_container_width=True)
