"""Verification tests for combined_weather_markov.py.

Verification asks "Was the model made right?" (Sokolowski & Banks, Ch. 6):
does the code do what its design says? Each check feeds the code a small,
hand-made input whose correct answer is known, then compares.
No internet needed: no real weather data is used.

Put this file next to combined_weather_markov.py.
Install: pip install numpy pandas requests
Run:     python verify_weather_model.py
"""

import numpy as np
import pandas as pd

from .. import combined_weather_markov as model

results = []


def check(part, description, passed):
    """Record and print one check."""
    results.append((part, description, bool(passed)))
    print(f"  [{'PASS' if passed else 'FAIL'}] {description}")


def raises(function, *args):
    """True if calling function(*args) raises a ValueError."""
    try:
        function(*args)
    except ValueError:
        return True
    return False


def week(rain=0.0, wind=0.0, humidity=50.0):
    """One weekly row, in the format classify_weather expects."""
    return pd.Series({"precipitation_sum": rain,
                      "wind_speed_10m_max": wind,
                      "relative_humidity_2m_mean": humidity})


# ---------- 1. Data handling: get_historical_weather ----------

def fake_download(daily):
    """Make the model's download return our own daily data instead."""
    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"daily": daily}
    model.requests.get = lambda *args, **kwargs: FakeResponse()


def test_data_handling():
    print("\n1. DATA HANDLING (get_historical_weather)")
    # 2024-01-03 is a Wednesday, so the first 5 days are a partial week.
    # Then two full Monday-Sunday weeks: Jan 8-14 and Jan 15-21.
    days = pd.date_range("2024-01-03", "2024-01-21")
    rain = [1.0] * len(days)
    wind = list(range(len(days)))          # 0, 1, 2, ... so the max is easy
    humidity = [60.0] * len(days)
    fake_download({"time": days.strftime("%Y-%m-%d").tolist(),
                   "precipitation_sum": rain,
                   "wind_speed_10m_max": wind,
                   "relative_humidity_2m_mean": humidity})
    weekly = model.get_historical_weather()

    check("Data", "Partial first week is dropped; 2 full weeks kept",
          len(weekly) == 2)
    check("Data", "Weeks are labeled by their Sunday (Jan 14, Jan 21)",
          list(weekly.index.strftime("%Y-%m-%d")) == ["2024-01-14", "2024-01-21"])
    first = weekly.iloc[0]
    check("Data", "Weekly rain = sum of 7 days (7.0 mm)",
          first["precipitation_sum"] == 7.0)
    check("Data", "Weekly wind = max of 7 days (11 km/h)",
          first["wind_speed_10m_max"] == 11)
    check("Data", "Weekly humidity = mean of 7 days (60%)",
          first["relative_humidity_2m_mean"] == 60.0)

    # Same data, but one day of rain missing in the first full week.
    rain_missing = list(rain)
    rain_missing[6] = None                 # 2024-01-09
    fake_download({"time": days.strftime("%Y-%m-%d").tolist(),
                   "precipitation_sum": rain_missing,
                   "wind_speed_10m_max": wind,
                   "relative_humidity_2m_mean": humidity})
    weekly = model.get_historical_weather()
    check("Data", "A week with a missing rain day is dropped (design: dropna)",
          "2024-01-14" not in weekly.index.strftime("%Y-%m-%d"))


# ---------- 2. Classification: classify_weather ----------

def test_classification():
    print("\n2. CLASSIFICATION (classify_weather), thresholds at their edges")
    cases = [
        # (description, weekly values, expected answer)
        ("Rain 9.9 mm -> not rainy", week(rain=9.9), ("sunny", "dry")),
        ("Rain 10 mm -> rainy light", week(rain=10), ("rainy", "light")),
        ("Rain 24.9 mm -> rainy light", week(rain=24.9), ("rainy", "light")),
        ("Rain 25 mm -> rainy medium", week(rain=25), ("rainy", "medium")),
        ("Rain 74.9 mm -> rainy medium", week(rain=74.9), ("rainy", "medium")),
        ("Rain 75 mm -> rainy heavy", week(rain=75), ("rainy", "heavy")),
        ("Wind 34.9 km/h -> not windy", week(wind=34.9), ("sunny", "dry")),
        ("Wind 35 km/h -> windy light", week(wind=35), ("windy", "light")),
        ("Wind 45 km/h -> windy medium", week(wind=45), ("windy", "medium")),
        ("Wind 60 km/h -> windy strong", week(wind=60), ("windy", "strong")),
        ("Humidity 69.9% -> sunny dry", week(humidity=69.9), ("sunny", "dry")),
        ("Humidity 70% -> sunny humid", week(humidity=70), ("sunny", "humid")),
        ("Rain 30 + wind 70 -> rainy wins over windy", week(rain=30, wind=70),
         ("rainy", "medium")),
        ("Wind 50 + humidity 90 -> windy wins over sunny",
         week(wind=50, humidity=90), ("windy", "medium")),
    ]
    for description, row, expected in cases:
        check("Classification", description, model.classify_weather(row) == expected)
    check("Classification", "Tropical flag overrides everything",
          model.classify_weather(week(rain=100), tropical=True)
          == ("tropical", "tropical"))


# ---------- 3. Matrix estimation: calculate_markov_matrix ----------

def test_matrix():
    print("\n3. MATRIX ESTIMATION (calculate_markov_matrix), against hand calculation")
    # Sequence a, a, b, a has transitions a->a, a->b, b->a.
    m = model.calculate_markov_matrix(["a", "a", "b", "a"], ["a", "b"], alpha=0)
    check("Matrix", "No smoothing: row a = [0.5, 0.5], row b = [1, 0]",
          np.allclose(m.to_numpy(), [[0.5, 0.5], [1.0, 0.0]]))

    m = model.calculate_markov_matrix(["a", "a", "b", "a"], ["a", "b"], alpha=0.1)
    check("Matrix", "Smoothing 0.1: row b = [1.1, 0.1] / 1.2",
          np.allclose(m.loc["b"].to_numpy(), [1.1 / 1.2, 0.1 / 1.2]))
    check("Matrix", "Every row sums to 1",
          np.allclose(m.sum(axis=1), 1.0))
    check("Matrix", "Every probability is between 0 and 1",
          ((m >= 0) & (m <= 1)).all().all())

    # In a, a, b the state b is never left, so its row falls back to
    # how often each state appears: a = 2/3, b = 1/3.
    m = model.calculate_markov_matrix(["a", "a", "b"], ["a", "b"])
    check("Matrix", "State never left -> row = overall shares [2/3, 1/3]",
          np.allclose(m.loc["b"].to_numpy(), [2 / 3, 1 / 3]))
    check("Matrix", "Empty history raises an error",
          raises(model.calculate_markov_matrix, [], ["a", "b"]))


# ---------- 4. Building the chains: build_weather_markov_chains ----------

def make_weeks(rows, start="2024-01-07"):
    """Weekly table from a list of week() rows, labeled by Sundays."""
    index = pd.date_range(start, periods=len(rows), freq="W-SUN")
    return pd.DataFrame(rows, index=index)


def test_chains():
    print("\n4. BUILDING THE CHAINS (build_weather_markov_chains)")
    rows = [week(rain=12), week(rain=30), week(wind=50), week(rain=80),
            week(humidity=80), week(rain=12)]
    weekly = make_weeks(rows)
    data, weather_m, severity_m = model.build_weather_markov_chains(weekly)

    check("Chains", "Weeks are labeled with the classifier's answers",
          data["weather"].tolist() == ["rainy", "rainy", "windy", "rainy", "sunny", "rainy"])
    check("Chains", "Only weather types seen in the data become states",
          list(weather_m.index) == ["rainy", "windy", "sunny"])
    check("Chains", "Severity chain uses rainy weeks in time order "
                    "(light, medium, heavy, light)",
          data.loc[data["weather"] == "rainy", "severity"].tolist()
          == ["light", "medium", "heavy", "light"])
    check("Chains", "A severity matrix exists for each non-tropical type",
          set(severity_m) == {"rainy", "windy", "sunny"})

    # Mark the 3rd week (Sunday 2024-01-21) as tropical.
    data, weather_m, severity_m = model.build_weather_markov_chains(
        weekly, {"2024-01-21"})
    check("Chains", "A listed tropical week becomes a tropical state",
          "tropical" in weather_m.index and "tropical" not in severity_m)

    # A date that is not a week's Sunday (2024-01-17 is a Wednesday).
    data, weather_m, _ = model.build_weather_markov_chains(weekly, {"2024-01-17"})
    check("Chains", "A tropical date that is not a Sunday is reported, "
                    "not silently ignored",
          "tropical" in weather_m.index)

    check("Chains", "Empty data raises an error",
          raises(model.build_weather_markov_chains, weekly.iloc[0:0]))


# ---------- 5. Simulation: next_weather and simulate_weather ----------

def test_simulation():
    print("\n5. SIMULATION (next_weather, simulate_weather)")
    states = ["rainy", "windy", "sunny"]
    weather_m = pd.DataFrame([[0.6, 0.1, 0.3],
                              [0.3, 0.2, 0.5],
                              [0.5, 0.1, 0.4]], index=states, columns=states)
    severity_m = {
        "rainy": pd.DataFrame([[0.7, 0.2, 0.1], [0.3, 0.5, 0.2], [0.2, 0.3, 0.5]],
                              index=model.SEVERITY_TYPES["rainy"],
                              columns=model.SEVERITY_TYPES["rainy"]),
        "windy": pd.DataFrame([[0.8, 0.1, 0.1], [0.4, 0.4, 0.2], [0.3, 0.3, 0.4]],
                              index=model.SEVERITY_TYPES["windy"],
                              columns=model.SEVERITY_TYPES["windy"]),
        "sunny": pd.DataFrame([[0.9, 0.1], [0.2, 0.8]],
                              index=model.SEVERITY_TYPES["sunny"],
                              columns=model.SEVERITY_TYPES["sunny"]),
    }

    sim = model.simulate_weather(100_000, "rainy", weather_m, severity_m, seed=1)

    # Weather chain: count transitions in the simulation and compare.
    seq = ["rainy"] + sim["weather"].tolist()
    counted = pd.crosstab(pd.Series(seq[:-1]), pd.Series(seq[1:]),
                          normalize="index").reindex(index=states, columns=states)
    gap = (counted - weather_m).abs().max().max()
    check("Simulation", f"Weather transitions match the matrix "
                        f"(largest gap {gap:.3f}, limit 0.02)", gap < 0.02)

    # Severity chain: compare consecutive occurrences of the same type.
    for w in ["rainy", "sunny"]:
        sev = sim.loc[sim["weather"] == w, "severity"].tolist()
        counted = pd.crosstab(pd.Series(sev[:-1]), pd.Series(sev[1:]),
                              normalize="index").reindex(
            index=severity_m[w].index, columns=severity_m[w].columns)
        gap = (counted - severity_m[w]).abs().max().max()
        check("Simulation", f"{w} severity follows its previous {w} week "
                            f"(largest gap {gap:.3f}, limit 0.02)", gap < 0.02)

    # First occurrence: the code comment says it draws uniformly (weather.py).
    # A matrix where the next week is always windy isolates the windy draw.
    always_windy = pd.DataFrame(0.0, index=states, columns=states)
    always_windy["windy"] = 1.0
    first = []
    for seed in range(3000):
        _, severity = model.next_weather("sunny", {}, always_windy, severity_m,
                                         np.random.default_rng(seed))
        first.append(severity)
    shares = pd.Series(first).value_counts(normalize=True)
    check("Simulation", "First windy severity is uniform (1/3 each), as the comment says",
          len(shares) == 3 and shares.between(0.30, 0.37).all())

    # Output format and reproducibility.
    short = model.simulate_weather(20, "sunny", weather_m, severity_m, seed=42)
    check("Simulation", "Output has one row per week, numbered 1 to 20",
          short["week"].tolist() == list(range(1, 21)))
    check("Simulation", "Every severity is valid for its weather type",
          all(s in model.SEVERITY_TYPES[w]
              for w, s in zip(short["weather"], short["severity"])))
    again = model.simulate_weather(20, "sunny", weather_m, severity_m, seed=42)
    other = model.simulate_weather(20, "sunny", weather_m, severity_m, seed=43)
    check("Simulation", "Same seed gives identical output", short.equals(again))
    check("Simulation", "Different seed gives different output", not short.equals(other))
    check("Simulation", "Unknown starting weather raises an error",
          raises(model.simulate_weather, 5, "snowy", weather_m, severity_m))

    # Tropical: fixed severity and leaves the severity memory alone.
    tropical_m = pd.DataFrame([[0, 1.0], [1.0, 0]], index=["sunny", "tropical"],
                              columns=["sunny", "tropical"])
    memory = {"sunny": "humid"}
    result = model.next_weather("sunny", memory, tropical_m, severity_m,
                                np.random.default_rng(0))
    check("Simulation", "Tropical week returns ('tropical', 'tropical') "
                        "and leaves severity memory unchanged",
          result == ("tropical", "tropical") and memory == {"sunny": "humid"})


def main():
    print("VERIFICATION OF combined_weather_markov.py")
    test_data_handling()
    test_classification()
    test_matrix()
    test_chains()
    test_simulation()

    table = pd.DataFrame(results, columns=["part", "check", "passed"])
    summary = table.groupby("part", sort=False)["passed"].agg(["sum", "count"])
    summary.columns = ["passed", "total"]
    print("\nSUMMARY")
    print(summary.to_string())
    failed = table[~table["passed"]]
    print(f"\n{int(table['passed'].sum())} of {len(table)} checks passed.")
    if len(failed):
        print("Failed checks:")
        for _, row in failed.iterrows():
            print(f"  - {row['part']}: {row['check']}")


if __name__ == "__main__":
    main()
