"""Validation tests for combined_weather_markov.py.

Follows the validation methods in Sokolowski & Banks, Principles of
Modeling and Simulation (2009):
  Test 1  Predictive validation (Ch. 6): train on past years, predict a
          held-out year, compare with what actually happened.
  Test 2  Statistical validation (Ch. 6): compare model and history.
  Test 3  Sensitivity analysis (Ch. 6): change inputs, see what moves.
Every comparison uses many replications (Ch. 5), not one run.

Put this file next to combined_weather_markov.py.
Install: pip install numpy pandas requests scipy
Run:     python validate_weather_model.py
"""

import os

import numpy as np
import pandas as pd
from scipy import stats

import combined_weather_markov as model

N_RUNS = 300                         # replications per held-out year
TEST_YEARS = range(2019, 2026)       # each year is held out once
WET_MONTHS = [6, 7, 8, 9]            # Jun-Sep
DRY_MONTHS = [12, 1, 2, 3]           # Dec-Mar
CACHE = "weekly_weather.csv"         # saved so reruns skip the download


# ---------- helpers ----------

def load_weeks():
    """Weekly data from the model's own download, cached to a CSV file."""
    if os.path.exists(CACHE):
        return pd.read_csv(CACHE, index_col=0, parse_dates=True)
    weekly = model.get_historical_weather()
    weekly.to_csv(CACHE)
    return weekly


def label_weeks(weekly):
    """Weather type of each real week, using the model's own classifier."""
    types = [model.classify_weather(row)[0] for _, row in weekly.iterrows()]
    return pd.Series(types, index=weekly.index)


def rainy_share(types, months=None):
    """Fraction of weeks that are rainy (optionally only in some months)."""
    if months:
        types = types[types.index.month.isin(months)]
    return (types == "rainy").mean()


def mean_rainy_spell(types):
    """Average length, in weeks, of an unbroken run of rainy weeks."""
    spells, run = [], 0
    for t in types:
        if t == "rainy":
            run += 1
        elif run:
            spells.append(run)
            run = 0
    if run:
        spells.append(run)
    return np.mean(spells) if spells else 0.0


def long_run_mix(matrix):
    """Long-run share of each weather type implied by a transition matrix."""
    p = np.linalg.matrix_power(matrix.to_numpy(), 1000)[0]
    return pd.Series(p, index=matrix.index).round(3)


# ---------- Test 1: predictive validation ----------

def test_predictive(weekly):
    print("\nTEST 1: PREDICTIVE VALIDATION")
    print(f"Each year held out, model trained on earlier years, {N_RUNS} runs each.\n")

    measures = {
        "Rainy share (all year)": lambda s: rainy_share(s),
        "Rainy spell length (wks)": lambda s: mean_rainy_spell(s),
        "Rainy share Jun-Sep": lambda s: rainy_share(s, WET_MONTHS),
        "Rainy share Dec-Mar": lambda s: rainy_share(s, DRY_MONTHS),
    }
    rows = []
    for year in TEST_YEARS:
        train = weekly[weekly.index.year < year]
        test = weekly[weekly.index.year == year]
        _, weather_m, severity_m = model.build_weather_markov_chains(train)
        start = label_weeks(train).iloc[-1]
        actual = label_weeks(test)

        # N_RUNS simulated versions of the held-out year, on its real dates
        runs = []
        for seed in range(N_RUNS):
            sim = model.simulate_weather(len(test), start, weather_m,
                                         severity_m, seed=seed)
            runs.append(pd.Series(sim["weather"].values, index=test.index))

        for name, measure in measures.items():
            sim_values = np.array([measure(r) for r in runs])
            low, high = np.percentile(sim_values, [2.5, 97.5])
            observed = measure(actual)
            rows.append({"year": year, "measure": name,
                         "observed": observed, "model": sim_values.mean(),
                         "inside_95": low <= observed <= high,
                         "observed_higher": observed > sim_values.mean()})

    results = pd.DataFrame(rows)
    summary = results.groupby("measure", sort=False).agg(
        observed=("observed", "mean"),
        model=("model", "mean"),
        years_inside_95=("inside_95", "sum"),
        years_observed_higher=("observed_higher", "sum"),
    ).round(2)
    print(summary.to_string())
    print(f"\n(out of {len(TEST_YEARS)} years)")

    # Is the model wrong in the same direction every year? (sign test)
    n = len(TEST_YEARS)
    for name in ["Rainy share Jun-Sep", "Rainy share Dec-Mar"]:
        k = int(summary.loc[name, "years_observed_higher"])
        p = stats.binomtest(k, n, 0.5).pvalue
        print(f"{name}: real weather above model in {k}/{n} years, sign test p = {p:.3f}")
    return results


# ---------- Test 2: statistical validation ----------

def test_statistical(weekly):
    print("\nTEST 2: STATISTICAL VALIDATION\n")
    history, weather_m, severity_m = model.build_weather_markov_chains(weekly)

    # 2a. Overall weather + severity mix: history vs a long simulation
    sim = model.simulate_weather(52_000, history["weather"].iloc[-1],
                                 weather_m, severity_m, seed=7)
    model_mix = (sim["weather"] + "-" + sim["severity"]).value_counts(normalize=True)
    hist_counts = (history["weather"] + "-" + history["severity"]).value_counts()
    hist_counts = hist_counts.reindex(model_mix.index, fill_value=0)
    table = pd.DataFrame({"history": hist_counts / hist_counts.sum(),
                          "model": model_mix}).round(3)
    print(table.to_string())
    p = stats.chisquare(hist_counts, model_mix * hist_counts.sum()).pvalue
    print(f"Overall mix, history vs model: chi-square p = {p:.2f} (p > 0.05 = no detectable difference)")

    # 2b. Does real weather depend on the month? (the model assumes it does not)
    p = stats.chi2_contingency(pd.crosstab(history.index.month, history["weather"]))[1]
    print(f"Real weather depends on month: chi-square p = {p:.1e} (p < 0.05 = yes)")

    # 2c. Does severity depend on the previous severity? (the 2nd chain assumes it does)
    for weather in ["rainy", "sunny"]:
        seq = history.loc[history["weather"] == weather, "severity"].tolist()
        p = stats.chi2_contingency(pd.crosstab(pd.Series(seq[:-1]), pd.Series(seq[1:])))[1]
        print(f"{weather} severity depends on previous {weather} week: chi-square p = {p:.2f} (p > 0.05 = no memory)")


# ---------- Test 3: sensitivity analysis ----------

def test_sensitivity(weekly):
    print("\nTEST 3: SENSITIVITY ANALYSIS (long-run share of each weather type)\n")
    history, weather_m, _ = model.build_weather_markov_chains(weekly)
    rows = {"As written": long_run_mix(weather_m)}

    # Smoothing strength
    labels = list(weather_m.index)
    for alpha in [0.01, 1.0]:
        m = model.calculate_markov_matrix(history["weather"].tolist(), labels, alpha=alpha)
        rows[f"Smoothing alpha = {alpha}"] = long_run_mix(m)

    # Rain and wind thresholds 20% lower / higher.
    # Dividing the data by s has the same effect as multiplying the thresholds by s.
    for scale in [0.8, 1.2]:
        shifted = weekly.copy()
        shifted[["precipitation_sum", "wind_speed_10m_max"]] /= scale
        _, m, _ = model.build_weather_markov_chains(shifted)
        rows[f"Thresholds x {scale}"] = long_run_mix(m)

    print(pd.DataFrame(rows).T.fillna(0).to_string())
    print("\nGrid point check: add  \"cell_selection\": \"sea\"  to params in")
    print("get_historical_weather(), delete weekly_weather.csv, and rerun.")


def main():
    weekly = load_weeks()
    print(f"Data: {len(weekly)} complete weeks, "
          f"{weekly.index.min().date()} to {weekly.index.max().date()}")
    test_predictive(weekly)
    test_statistical(weekly)
    test_sensitivity(weekly)


if __name__ == "__main__":
    main()
