# MarketPulse ledger · Rambo

Shared data store for **MarketPulse**, a multi-agent system that forecasts NIFTY 50, NIFTY BANK and BSE SENSEX on NSE trading days. **Rambo** is its orchestrator agent.

| Time (IST, trading days) | Run | Writes |
|---|---|---|
| 08:35 | Pre-market forecast | `PREMARKET` |
| 10:12 – 15:12 hourly | Intraday tracker | `HOURLY` |
| 16:03 | Prediction vs actual evaluation | `EOD` |

- `ledger/index.json` lists the newest 400 entries (the app reads this first).
- `ledger/entries/<trade_date>/<TYPE>-<HHMM>.json` holds the full entries (mp v1 schema, see `tools/mp_ledger.py`).
- `tools/mp_ledger.py add entry.json` validates guardrail G3 and the schema, stores the entry and rebuilds the index.
- `MarketPulse/` holds the pre-open direction model (UP / DOWN / SIDEWAYS with calibrated confidence), its walk-forward backtest and the daily scorecard. See `MarketPulse/README.md`.
- `android/` holds the Rambo Android app. GitHub Actions builds it and publishes the APK as a Release.

Analysis only. Not investment advice.
