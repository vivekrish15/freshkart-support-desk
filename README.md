# FreshKart AI Support Desk: L1 architecture POC

This is a simple, working proof of concept for FreshKart, a fictional Indian quick-commerce grocery company. It shows how an AI-assisted support desk would handle customer tickets, and what that would cost compared with all-human support today.

It is built with Streamlit, uses GPT-4o-mini through OpenRouter, and runs on mock data.

> FreshKart is fictional and the data is synthetic. All amounts are in US dollars. "Now" in the scenario is 12 Oct 2026, 19:30.

## The problem
| Metric | Today | Target |
|---|---|---|
| First response | 14 min | 2 min SLA (the design adds a < 3 s first reply) |
| Handling time | 7.5 min | under 3 min |
| CSAT | 3.4 / 5 | 4.2 |
| Refund leakage | about $130k / month | wrong approvals and fraud |
| Consistency | same case, different outcomes | same case, same outcome, with a reason |

The work runs about 2.2× ahead of the people available to do it. 22,000 tickets × 7.5 min is 2,750 agent-hours a day, against about 1,260 available from 180 agents. Refund leakage of about $130k a month is roughly twice the support payroll.

## How a ticket flows
```
CUSTOMER ─► 1 Channel (chat | WhatsApp | voice transcript)
          ─► 2 Instant ack (template, < 3 s, no LLM) ─────────────► customer
          ─► 3 PII redaction (name/phone/email/card/UPI/address → tokens)
          ─► 4 Understand: GPT-4o-mini → JSON (language, intent, items, sentiment)
                (keyword fallback if the model is down)
          ─► 5 Fetch context with code, not the LLM:
                orders · warehouse batch/expiry · customer + fraud score · rider GPS · payments
          ─► 6 Decision engine (deterministic, versioned rules)
                ├─ AUTO_RESOLVE       where is my order, refund status, small item refund ≤ $12
                ├─ HUMAN_COPILOT      baby products, > $12, fraud, payment dispute, rider, unclear
                └─ FOOD_SAFETY_ALERT  block batch, pull stock, notify QA, then a specialist
          ─► 7 Reply: GPT-4o-mini in the customer's language; PII re-filled locally ─► customer
          ─► 8 Audit log: reason code, rules fired, policy version, tokens, $, latency
```
**The LLM never approves refunds.** It only reads and writes text, and every decision comes from the rules in [freshkart/policy.py](freshkart/policy.py).

## How the brief's rules are met
| Rule | How |
|---|---|
| LLM spend < 2¢ per ticket | Two small GPT-4o-mini calls per ticket: about 2.4k input and 0.4k output tokens, about $0.0006 |
| First reply < 3 s | A template acknowledgement is sent before any model call; the app measures it and shows the time |
| Ops can see why | Each decision has a reason code, the rules fired and the policy version, all in the audit log and Ops Console |
| No unnecessary PII to the model | [freshkart/pii.py](freshkart/pii.py) redacts the text first, and the audit log stores only the redacted version |
| Six case types always go to a human | Rules R1–R6 route food safety, baby products, refunds > $12, fraud, payment disputes and rider complaints to a person |

## The app (4 tabs)
1. **Support Desk**: pick one of 11 preset tickets or write your own. You see the instant acknowledgement, the final reply, a decision card with the reason, and a trace of all 8 steps with timings, tokens and cost. Presets cover English, Hindi, Hinglish, Kannada and Telugu.
2. **Ops Console**: headline numbers, the human queue with a suggested action for each case, food-safety batch alerts, the full audit log and the policy rule table.
3. **Architecture**: the L1 diagram.
4. **Business Case**: cost per ticket today against the AI desk, a monthly before-and-after comparison, staffing needed at normal volume and at 3× peaks, payback, and a sensitivity grid. All assumptions are adjustable with sliders.

## Run it
```bash
python -m venv .venv
.venv\Scripts\activate            # Windows  (source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt
copy .env.example .env            # then put your key in .env
streamlit run app.py              # http://localhost:8501
pytest                            # 36 tests: policy, PII, cost model, pipeline, UI
```
`.env` settings:
- `OPENROUTER_API_KEY`: an OpenRouter key (`sk-or-…`). An OpenAI key (`sk-…`) also works; the app detects which kind it is and calls OpenAI directly.
- `MODEL`: defaults to `openai/gpt-4o-mini`.
- `FRESHKART_OFFLINE=1`: forces the keyword and template fallback.

The app works without a working key. Understanding then falls back to keywords and replies to templates. The rules and decisions are the same either way, and the sidebar shows which mode is in use.

## Project layout
```
app.py                    Streamlit UI
freshkart/
  pipeline.py             handle_ticket(): the 8 steps plus the trace
  policy.py               decision engine and rule table (POLICY_VERSION)
  llm.py                  GPT-4o-mini via LangChain: structured understanding and reply writer
  fallback.py             language detection and keyword intent fallback
  templates.py            acknowledgements and fallback replies in 5 languages
  pii.py                  redaction and local restore
  mock_systems.py         order, warehouse, customer, rider and payment "systems" (CSV)
  audit.py                SQLite audit log and alerts
  cost_model.py           cost per ticket and business case
  presets.py              11 demo tickets with expected outcomes
data/*.csv                synthetic data (includes the expired baby-formula batch)
tests/                    pytest suite, including headless UI tests (Streamlit AppTest)
```

## Main cost assumptions
These can all be changed in the Business Case tab.

| Assumption | Value | Why |
|---|---|---|
| Auto-resolve rate | 60% | About 30% of tickets must go to a human under the rules; the rest are routine |
| Copilot handling time | 3.0 min | The brief's target; evidence is fetched and the reply drafted before the agent sees the case |
| Leakage reduction | 55% | Batch, pick-scan and fraud checks run before any refund |
| Channel mix | 70% chat / 20% WhatsApp / 10% voice | |
| Voice cost | $0.025/min, 2.5 min per call | Covers telephony, streaming speech-to-text and text-to-speech |
| Cloud infrastructure, platform team, build | $3k/month, $6k/month, $60k one-off (amortised over 12 months) | |
