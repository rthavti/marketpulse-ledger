# MarketPulse direction calls

Pre-open calls for NIFTY 50, NIFTY BANK and BSE SENSEX: will today close **UP**, **DOWN** or **SIDEWAYS** versus yesterday's close? A call is shown only when the model's calibrated probability is **70% or more**; otherwise the output says **NO CALL** and which way it leans. A daily scorecard checks every call against the actual close, so you can see whether 70% calls really come true about 70% of the time.

> **Decision support only, not investment advice.** No model can promise 70-80% accuracy on daily index direction. What this code does promise is honesty: it only speaks when its own track record says it should, and the scorecard shows when it doesn't.

## What goes in (all known by 09:10 IST)

| Input | Source | Timing rule |
|---|---|---|
| Index's own OHLC history: 1/2/5/20-day returns, 20/50-day MA gaps, 10/60-day volatility, yesterday's range and close location | Yahoo Finance | up to yesterday's close |
| Other two Indian indices' previous-day returns | Yahoo Finance | yesterday's close |
| S&P 500, Nasdaq (1 and 5-day returns, staleness after US holidays) | Yahoo Finance | last US close before today (lands 01:30-02:30 IST) |
| Brent crude, USD/INR, India VIX | Yahoo Finance | last close before today |
| Nikkei and Hang Seng **opening** gap | Yahoo Finance | today's open only (05:30 / 07:00 IST); their close is never used |
| FII / DII net cash flows | **optional** CSV you supply | previous session (NSE publishes after the close) |

**FII/DII flows:** there is no reliable free historical API (NSE's site blocks automated clients). Put a CSV at `data/fii_dii_flows.csv` with columns `date,fii_net,dii_net` (Rs crore) and the features switch on automatically. GIFT Nifty and the 09:00-09:08 pre-open auction price would be the strongest inputs but have no free daily history; they are not used.

Look-ahead bias is guarded by tests: changing any data after day T, or any market's close on day T, must leave day T's features unchanged.

## Labels

`SIDEWAYS` when |close / previous close - 1| < **0.30%**, otherwise `UP` or `DOWN`. Why 0.30%: NIFTY's daily moves have a standard deviation near 1%, so this band marks roughly a quarter of days as sideways, and a move that small is mostly eaten by intraday costs and slippage, so it isn't worth trading on. Change it with `--band-pct`, or use `--band-mode vol --band-k 0.35` for a band that widens and narrows with 60-day volatility.

## Model

Regularised multinomial logistic regression (`--model logreg`, default) or histogram gradient boosting (`--model gbm`). Each training window is split in time: the base model is fitted on the earlier 75% and its probabilities are calibrated (Platt sigmoid by default, `--calibration isotonic` available) on the later 25%. So "70%" means what the model scored on days it hadn't trained on.

## Commands

Run from this folder (`MarketPulse/`) after `pip install -r requirements.txt`:

```bash
python -m marketpulse fetch        # download prices into data/cache
python -m marketpulse backtest     # walk-forward backtest -> reports/backtest_summary.md/.json
python -m marketpulse train        # retrain if the model is 7+ days old (--force to retrain now)
python -m marketpulse predict      # today's pre-open calls, logged to scorecard/calls.csv
python -m marketpulse postclose    # after 15:30 IST: score today's calls, print the running hit rate
python -m marketpulse scorecard    # print the running scorecard and the gap log summary
python -m marketpulse gapcheck --date 2026-12-19 --implied-open 25800   # before 09:15: log GIFT Nifty's implied open
```

Add `--synthetic` to any command to run on generated data without network (it only tests the code).
Useful options: `--call-threshold 0.7`, `--band-pct 0.3`, `--model gbm`, `--refit-every 5`, `--retrain-every-days 7`, `--indices NIFTY`.

### Daily routine

| When (IST, trading days) | Command | What it does |
|---|---|---|
| 08:00 | `fetch`, `train`, `predict` | Retrains only when the model is 7+ days old (so weekly), then logs the day's calls |
| 16:30 | `fetch`, `postclose` | Scores the calls against the close, updates `scorecard/calls.csv` and `reports/scorecard_summary.json` |

"Retraining" moves the model's training cut-off forward (recorded in `models/state.json`); the model itself is rebuilt from that cut-off each run, so no binary model files live in git. Retraining weekly rather than daily avoids chasing one day's noise; change it with `--retrain-every-days`.

## Gap reversals (learning from 18 Dec 2026)

On 18 Dec 2026 GIFT Nifty implied a gap-up of about +59 points after a strong US session (S&P 500 +3.2%, Nasdaq above +4%), but Nifty opened about 66 points down. Brent had bounced overnight and the BoJ decision was due. That day is the first row of `scorecard/gaps.csv`. It is not in `calls.csv`, because the model made no call that day.

Two things came out of it:

* **Gap log and GIFT input.** `gapcheck` records GIFT Nifty's implied open before 09:15; the post-close run fills in the exchange's actual open and marks the day a reversal when the two point opposite ways. Logged implied gaps become the model input `gift_gap`, so the model learns how far to trust GIFT Nifty as rows build up. GIFT Nifty has no free history, so this input is only as good as the days you log.
* **Crude-versus-US guard.** When the S&P 500 closed up 1%+ and Brent also rose 1%+ over the same session, every probability is pulled 35% of the way toward one third each, so far fewer of those days clear the 70% bar. It is a rule, not learned; the backtest reports how many such days there were and how the model did on them, so you can judge it. Tune with `--conflict-haircut` (0 turns it off), `--conflict-us-min`, `--conflict-crude-min`. The overlap of the two moves is also a model input (`us_crude_conflict`).

## GitHub Actions

* `.github/workflows/marketpulse-daily.yml` runs the routine above on a schedule (cron is UTC: 02:30 and 11:00, Mon-Fri) and commits the scorecard. Scheduled workflows only run from `main`, so this starts once the branch is merged. You can also start either mode by hand from the Actions tab.
* `.github/workflows/marketpulse-backtest.yml` runs the tests and the full backtest on every pull request touching `MarketPulse/` and on demand. Results appear in the run summary and as an artifact.

NSE holidays: the morning call is still logged, and the after-close run marks it `no_session` once the next session's close appears, so a holiday never counts as a miss.

## Files

```
marketpulse/config.py     tickers, band, threshold, model settings
marketpulse/data.py       Yahoo Finance download + CSV cache, optional FII/DII CSV
marketpulse/features.py   pre-open features and labels (no look-ahead)
marketpulse/model.py      calibrated classifier, NO CALL below threshold
marketpulse/backtest.py   walk-forward backtest, baselines, calibration table
marketpulse/scorecard.py  daily call log, settlement, running hit rate
marketpulse/gaps.py       GIFT Nifty implied open vs actual open, gap reversals
marketpulse/cli.py        commands above
tests/                    look-ahead, labelling, walk-forward, scorecard, end-to-end
```

## Reading the backtest

For each index the report gives: how many days got a 70%+ call and how often those were right (with a 95% range), the same at 50/60/80%, the average close-to-close move in the called direction (gross, before costs), a calibration table, and three naive baselines on the same days: always UP, repeat yesterday's label, and the training period's majority class. If the 70% hit rate's range sits below 70%, or the model doesn't beat the baselines, treat the calls as noise.
