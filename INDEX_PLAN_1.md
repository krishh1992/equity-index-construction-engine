# Top-10 Nifty 500 MQVLv Index Plan

## Summary
- Build a new custom **price-return** index that uses the official NIFTY MQVLv factor definitions from the [Method NIFTY Equity Indices PDF](https://www.niftyindices.com/Methodology/Method_NIFTY_Equity_Indices.pdf) and the [Nifty500 Multifactor MQVLv 50 factsheet](https://niftyindices.com/Factsheet/Factsheet_Nifty500MultifactorMQVLv50.pdf), but adapt the published design from **50 stocks / semi-annual** to **10 stocks / monthly**.
- Start the backtest on **January 1, 2008** with **base level 1000**, using **point-in-time Nifty 500 membership**, **NSE trading calendar**, **NSE price/reference datasets**, and a **separate point-in-time fundamentals source**.
- Support **both weighting modes** off the same selected basket: `equal` and `mqvlv_score`. Keep them config-driven so the engine can publish both variants from one monthly review run.

## Implementation Changes
- Define one strategy config object with: `universe=NIFTY500`, `selection_count=10`, `start_date=2008-01-01`, `base_level=1000`, `review_cutoff=last_nse_business_day_of_prior_month`, `effective_date=5th_nse_business_day`, `roll_days=3`, `return_type=price`, `weight_mode in {equal,mqvlv_score}`.
- Add four data-provider interfaces:
  - `CalendarProvider`: derive NSE equity business days from the official [NSE holidays page](https://www.nseindia.com/resources/exchange-communication-holidays) and observed trading sessions.
  - `UniverseProvider`: point-in-time Nifty 500 membership snapshots by date.
  - `PriceProvider`: NSE daily cash-market prices/volumes plus NSE corporate-action files to build adjusted price history.
  - `FundamentalsProvider`: point-in-time snapshots keyed by `effective_date`, with at least `roe`, `debt_to_equity`, `eps_growth_variability_5y`, `earnings_yield`, `book_to_price`, `sales_to_price`, `dividend_yield`, `shares_outstanding/free_float_shares`, and `promoter_pledge_pct`.
- Implement the full NIFTY-style eligibility screen before ranking:
  - minimum 1 year listing history as of review cutoff,
  - exclude bottom 10 percentile on trailing 6-month ADT,
  - exclude bottom 10 percentile on trailing 6-month turnover ratio,
  - exclude names with promoter pledge `> 20%`,
  - exclude non-F&O names that hit upper/lower circuit on `>= 20%` of trading days over the prior 6 months.
- Implement factor scoring on the screened universe:
  - `Momentum`: combine 6-month and 12-month adjusted price returns, each volatility-adjusted.
  - `Quality`: combine ROE, lower debt/equity, and lower 5-year EPS growth variability.
  - `Value`: combine E/P, B/P, S/P, and dividend yield.
  - `Low Volatility`: inverse of 1-year standard deviation of daily log returns.
  - Convert each factor to cross-sectional percentile ranks on the screened universe.
- Preserve the NIFTY two-stage selection logic, scaled to this product:
  - form a candidate pool as the **union of top 25 names on each factor**,
  - compute `mqvlv_composite = average(M, Q, V, Lv percentile scores)`,
  - select the **top 10** by composite score,
  - tie-break by higher trailing 6-month ADT, then symbol code.
- Implement monthly rebalance mechanics:
  - review data at prior month-end cutoff,
  - rebalance becomes effective on the **5th NSE business day** of the next month,
  - roll from old weights to new weights over **3 consecutive trading days** with a linear schedule: `1/3`, `2/3`, `3/3`.
- Implement target-weight logic:
  - `equal`: 10% each for the selected 10 names.
  - `mqvlv_score`: normalize selected names’ composite percentile scores to sum to 100%; no market-cap multiplier and no extra cap in v1.
- Produce three output datasets:
  - daily index levels,
  - monthly review/selection file with raw factors, percentiles, eligibility flags, and ranks,
  - daily constituent weights during and outside roll windows.

## Public Interfaces / Data Contracts
- `FundamentalsSnapshot` must be point-in-time and non-forward-looking: each row needs `symbol`, `effective_date`, and all factor/screen fields required above; the engine always uses the latest snapshot with `effective_date <= review_cutoff`.
- `DailyMarketData` must expose `date`, `symbol`, `close`, `adj_close`, `volume`, `traded_value`, and enough reference fields to derive turnover ratio and circuit-hit counts.
- Strategy outputs must expose `review_date`, `effective_date`, `roll_day`, `selected_flag`, `composite_score`, `target_weight_equal`, `target_weight_score`, and `index_level`.

## Test Plan
- Calendar tests for months with NSE holidays near the start of the month, ensuring the 5th business day is computed correctly.
- Rebalance tests proving the 3-day roll uses prior-month-end signals and transitions weights as `1/3 -> 2/3 -> full`.
- Factor tests on a toy universe verifying M/Q/V/Lv formulas, percentile ranking, top-25-per-factor candidate pool creation, and top-10 final selection.
- PIT safety tests ensuring universe membership and fundamentals use only data available on or before each review cutoff.
- End-to-end acceptance test from **January 1, 2008** onward that produces a valid daily index series starting at **1000** and monthly holdings for both weight modes.

## Assumptions
- If **January 1, 2008** is not an NSE trading day, initialize the index at level `1000` on the first trading day after that date.
- “Index business day” means **NSE equity trading day**, sourced from NSE’s official holiday/trading calendar rather than a separate custom NIFTY calendar.
- NSE remains the source of truth for calendar, prices, corporate actions, F&O status, and circuit/trading reference data; the separate source is only for point-in-time fundamentals and ownership/share-cap data that NSE price files do not fully provide.
