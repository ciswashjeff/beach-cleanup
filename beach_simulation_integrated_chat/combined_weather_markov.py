"""Virginia Key two-timescale weather Markov simulation (2016-2025).

1. A four-state weekly Markov chain selects rainy, windy, tropical, or sunny.
2. Four conditional nine-state HOURLY Markov chains (one per weekly type)
   generate hourly conditions and severity. All nine hourly states remain
   possible, while the weekly type has preferred probability.

Main does not receive transition matrices. Call initialize_weather() ONCE,
next_weekly_weather() once at the start of each simulated week, and
next_hourly_weather() once per simulated hour.

Hourly rain and wind severity thresholds are computed from the 33rd and 67th
percentiles of HISTORICAL HOURLY weather measurements. They are not weekly
severity labels, nor target frequencies in the future simulation.

Uses the Open-Meteo archive API; downloads historical hourly observations once
and caches them alongside this script for reuse by weather_reference.py.

Install: python3 -m pip install numpy pandas requests
Run:     python3 combined_weather_markov.py

Important: 'tropical' event weeks must be supplied from external storm records;
Open-Meteo precipitation/wind readings alone cannot positively identify a
named tropical cyclone. The two listed event weeks are illustrative and do not
constitute a complete storm archive.
"""

from pathlib import Path
import numpy as np
import pandas as pd
import requests

WEATHER_TYPES = ["rainy", "windy", "tropical", "sunny"]
SUBTYPES = {
    "rainy": ["light", "medium", "heavy"],
    "windy": ["light", "medium", "strong"],
    "sunny": ["dry", "humid"],
    "tropical": ["tropical"],
}
ALL_HOURLY_STATES = [f"{weather}:{subtype}"
                     for weather, subtypes in SUBTYPES.items()
                     for subtype in subtypes]

# SUNDAY dates for known storm-associated weeks. Keep aligned with the
# reference script (which imports these settings directly from this file).
TROPICAL_WEEKS = {"2017-09-10", "2020-11-08"}

# Preserve the earlier WEEKLY category rules; there are no weekly subtypes.
MIN_WEEKLY_WIND_KMH = 35.0  # highest wind recorded in the week
MIN_WEEKLY_RAIN_MM = 10.0   # total precipitation in the week

# Model preference: for a rainy week, 70% of hourly draws are rainy
# (light/medium/heavy combined), and 30% are other hourly conditions.
# This is a user-selected simulation assumption, NOT a statistic from the API.
PREFERRED_WEEK_TYPE_PROB = 0.70

# Hourly windy threshold = upper quartile (75th percentile) of nonrainy
# hourly wind speeds. Hourly windy *severity* = 33rd/67th percentiles among
# eligible high-wind hours; rain severity uses positive precipitation hours.
WINDY_HOUR_ACTIVATION_PERCENTILE = 0.75

LATITUDE = 25.731
LONGITUDE = -80.162
START_DATE = "2016-01-01"
END_DATE = "2025-12-31"
TIMEZONE = "America/New_York"
CACHE_PATH = Path(__file__).with_name("virginia_key_hourly_2016_2025.csv")
HOURS_IN_SIMULATED_WEEK = 168
HOUR_FIELDS = ["precipitation", "wind_speed_10m", "relative_humidity_2m", "pressure_msl"]


def get_historical_weather(force_download=False):
    """Return (hourly, weekly) data calculated from the SAME API hours.

    API hours are timestamped in Virginia Key local time. Complete weeks are
    seven Monday-Sunday calendar days; DST weeks can have 167 or 169 hours.
    """
    if CACHE_PATH.exists() and not force_download:
        hourly = pd.read_csv(CACHE_PATH, parse_dates=["time"])
    else:
        response = requests.get(
            "https://archive-api.open-meteo.com/v1/archive",
            params={
                "latitude": LATITUDE,
                "longitude": LONGITUDE,
                "start_date": START_DATE,
                "end_date": END_DATE,
                "hourly": ",".join(HOUR_FIELDS),
                "wind_speed_unit": "kmh",
                "precipitation_unit": "mm",
                "timezone": TIMEZONE,
            },
            timeout=120,
        )
        response.raise_for_status()
        payload = response.json()
        if "hourly" not in payload:
            raise ValueError(f"Open-Meteo returned no hourly records: {payload}")
        hourly = pd.DataFrame(payload["hourly"])
        hourly.to_csv(CACHE_PATH, index=False)
        print(f"Saved hourly API cache: {CACHE_PATH}")

    if not set(["time", *HOUR_FIELDS]).issubset(hourly.columns):
        raise ValueError("API/cache is missing one or more required hourly fields")

    hourly["time"] = pd.to_datetime(hourly["time"])
    for field in HOUR_FIELDS:
        hourly[field] = pd.to_numeric(hourly[field], errors="coerce")
    hourly = hourly.dropna(subset=HOUR_FIELDS).set_index("time").sort_index()
    hourly.index.name = "time"
    hourly["week_end"] = hourly.index.to_period("W-SUN").end_time.normalize()

    # Only use complete historical weeks. No restriction of exactly 168 hours:
    # the local-time API can return 167/169 during daylight-saving changes.
    weekly = hourly.resample("W-SUN").agg(
        precipitation_sum=("precipitation", "sum"),
        wind_speed_10m_max=("wind_speed_10m", "max"),
        relative_humidity_2m_mean=("relative_humidity_2m", "mean"),
        pressure_msl_mean=("pressure_msl", "mean"),
    )
    num_hours = hourly["precipitation"].resample("W-SUN").count()
    num_dates = pd.Series(hourly.index.normalize(), index=hourly.index).resample("W-SUN").nunique()
    complete_week = (num_dates == 7) & (num_hours >= 160)
    weekly = weekly.loc[complete_week].dropna()
    if weekly.empty:
        raise ValueError("No complete historical Monday-Sunday weeks found")

    hourly = hourly.loc[hourly["week_end"].isin(weekly.index)].copy()
    return hourly, weekly


def label_weekly_weather(weekly, tropical_weeks=None):
    """Assign ONLY four weekly labels, never light/medium/heavy to a week."""
    if tropical_weeks is None:
        tropical_weeks = TROPICAL_WEEKS
    data = weekly.copy()
    is_tropical = data.index.strftime("%Y-%m-%d").isin(set(tropical_weeks))
    data["weather"] = np.select(
        [is_tropical,
         data["wind_speed_10m_max"] >= MIN_WEEKLY_WIND_KMH,
         data["precipitation_sum"] >= MIN_WEEKLY_RAIN_MM],
        ["tropical", "windy", "rainy"], default="sunny",
    )
    return data


def _third_cutoffs(series, name):
    """Return numeric 33rd/67th percentile cutoffs, retaining observed units."""
    values = series.dropna().astype(float)
    if len(values) < 3:
        raise ValueError(f"Not enough historical observations for {name}")
    low, high = values.quantile([1 / 3, 2 / 3]).to_numpy()
    if low >= high:
        # Ties can be common in quantized rainfall records; using distinct
        # observed amounts preserves meaningful numeric category boundaries.
        unique = np.unique(values.to_numpy())
        if len(unique) < 3:
            raise ValueError(f"Fewer than 3 distinguishable {name} values")
        low, high = np.quantile(unique, [1 / 3, 2 / 3])
        print(f"NOTE: {name} has many repeated readings; cutoffs are "
              "based on thirds of distinct measured values.")
    return float(low), float(high)


def _rainfall_cutoffs(positive_rain):
    """Select observed hourly rain amounts near the 33rd/67th percentiles.

    Precipitation values are quantized (often 0.1 mm increments). The first
    tercile can coincide with the SMALLEST recorded wet-hour amount. If we
    classified light rain with `rain < first_cutoff`, that entire category
    would be empty. Instead the cutoffs are inclusive UPPER limits:

      0 < rain <= first_cutoff       -> light
      first_cutoff < rain <= second -> medium
      rain > second                -> heavy

    Choose observed amounts at/below the target percentiles, and guarantee
    distinct boundaries with at least one observed value in each subtype,
    provided that at least THREE different positive rain amounts exist.
    This does NOT force equal counts or percentages of future weather.
    """
    values = positive_rain.dropna().astype(float)
    unique = np.unique(values.to_numpy())
    unique = unique[unique > 0]
    if len(unique) < 3:
        raise ValueError(
            "Cannot identify light, medium and heavy rain from fewer than "
            "three distinct positive historical hourly rainfall amounts"
        )
    q33, q67 = values.quantile([1 / 3, 2 / 3]).to_numpy()
    # Quantiles are taken across ALL positive observations, rather than
    # equally weighting each unique amount. Clip indices only when ties or
    # extreme concentrations would otherwise empty a category.
    low_index = int(np.searchsorted(unique, q33, side="right") - 1)
    low_index = max(0, min(low_index, len(unique) - 3))
    high_index = int(np.searchsorted(unique, q67, side="right") - 1)
    high_index = max(low_index + 1, min(high_index, len(unique) - 2))
    return float(unique[low_index]), float(unique[high_index])


def calibrate_hourly_cutoffs(hourly, weekly):
    """Calculate hourly severity limits from API readings, not weekly totals."""
    regular = hourly.loc[
        hourly["week_end"].isin(weekly.index[weekly["weather"] != "tropical"])
    ]
    positive_rain = regular.loc[regular["precipitation"] > 0, "precipitation"]
    dry = regular.loc[regular["precipitation"] <= 0]
    wind_activation = float(dry["wind_speed_10m"].quantile(
        WINDY_HOUR_ACTIVATION_PERCENTILE))
    strong_wind_samples = dry.loc[dry["wind_speed_10m"] >= wind_activation,
                                  "wind_speed_10m"]
    rain_medium, rain_heavy = _rainfall_cutoffs(positive_rain)
    wind_medium, wind_strong = _third_cutoffs(strong_wind_samples, "hourly wind")
    humidity_boundary = float(regular["relative_humidity_2m"].median())
    return {
        # Backward-compatible keys; for rain, these are INCLUSIVE UPPER
        # limits for light and medium respectively (not lower bounds).
        "rain_medium_mm_per_hour": rain_medium,
        "rain_heavy_mm_per_hour": rain_heavy,
        "windy_hour_min_kmh": wind_activation,
        "wind_medium_kmh": wind_medium,
        "wind_strong_kmh": wind_strong,
        "sunny_humid_pct": humidity_boundary,
    }


def label_hourly_weather(hourly, weekly, cutoffs):
    """Label each observed hour, regardless of its dominant weekly type.

    Storm-identified weeks are assigned tropical hours as an event-week proxy;
    hours within those weeks should not be mistaken for confirmed cyclone
    conditions for each specific hour. The simulation itself allows mixed
    weather types within *every* week through the hourly transition sampler.
    """
    data = hourly.copy()
    data["weekly_weather"] = data["week_end"].map(weekly["weather"])
    tropical = data["weekly_weather"] == "tropical"
    raining = (data["precipitation"] > 0) & ~tropical
    windy = (~raining & ~tropical &
             (data["wind_speed_10m"] >= cutoffs["windy_hour_min_kmh"]))
    data["hour_weather"] = np.select(
        [tropical, raining, windy], ["tropical", "rainy", "windy"],
        default="sunny",
    )
    data["subtype"] = ""
    r = data["hour_weather"] == "rainy"
    w = data["hour_weather"] == "windy"
    s = data["hour_weather"] == "sunny"
    t = data["hour_weather"] == "tropical"
    # Both rainy boundaries are inclusive upper limits. Light rain MUST
    # include the smallest measurable nonzero rainfall amount (often 0.1 mm).
    data.loc[r, "subtype"] = np.select(
        [data.loc[r, "precipitation"] <= cutoffs["rain_medium_mm_per_hour"],
         data.loc[r, "precipitation"] <= cutoffs["rain_heavy_mm_per_hour"]],
        ["light", "medium"], default="heavy",
    )
    data.loc[w, "subtype"] = np.select(
        [data.loc[w, "wind_speed_10m"] < cutoffs["wind_medium_kmh"],
         data.loc[w, "wind_speed_10m"] < cutoffs["wind_strong_kmh"]],
        ["light", "medium"], default="strong",
    )
    data.loc[s, "subtype"] = np.where(
        data.loc[s, "relative_humidity_2m"] >= cutoffs["sunny_humid_pct"],
        "humid", "dry",
    )
    data.loc[t, "subtype"] = "tropical"
    data["state"] = data["hour_weather"] + ":" + data["subtype"]
    return data


def calculate_markov_matrix(states, labels, alpha=0.1):
    """Estimate P(next_state | current_state) with light smoothing.

    A state with no observed outgoing transitions falls back to the
    empirical prevalence of the labels in the history, not an NaN row.
    (Same algorithm as the original weekly Markov model.)
    """
    counts = pd.DataFrame(0.0, index=labels, columns=labels)
    for previous, current in zip(states[:-1], states[1:]):
        counts.loc[previous, current] += 1

    prevalence = pd.Series(states).value_counts().reindex(labels, fill_value=0)
    prevalence = prevalence.astype(float)
    if prevalence.sum() == 0:
        raise ValueError("Cannot estimate a Markov chain without observations.")
    prevalence /= prevalence.sum()

    result = counts.copy()
    for state in labels:
        if counts.loc[state].sum() == 0:
            result.loc[state] = prevalence.to_numpy()
        else:
            smoothed = counts.loc[state] + alpha
            result.loc[state] = smoothed / smoothed.sum()
    return result


# The five transition matrices and current weather state are PRIVATE.
# The beach main never imports, stores, or passes any matrix.
_chains = None
_generator = None
_weekly_current = None
_hourly_current = None
_training_summary = None


def _favor_weekly_type(matrix, weekly_type, preference):
    """Retain historically learned relative odds within favored/other groups.

    Each hourly matrix row allocates a fixed combined probability to hours
    matching its week type; the remaining states are still possible.
    """
    if not 0 < preference < 1:
        raise ValueError("preferred_probability must be strictly between 0 and 1")
    matching = np.array([state.startswith(weekly_type + ":")
                         for state in ALL_HOURLY_STATES])
    result = matrix.copy()
    for previous_state in ALL_HOURLY_STATES:
        weights = result.loc[previous_state, ALL_HOURLY_STATES].to_numpy(dtype=float)
        weights = weights + 1e-9
        weights[matching] *= preference / weights[matching].sum()
        weights[~matching] *= (1.0 - preference) / weights[~matching].sum()
        result.loc[previous_state, ALL_HOURLY_STATES] = weights / weights.sum()
    return result


def _build_weather_chains(weekly, hourly, preference):
    """Build one 4x4 weekly matrix and four conditional 9x9 hourly matrices.

    The Markov chains remain an implementation detail of this weather module.
    Hourly transitions are learned only across adjacent hours of the SAME
    observed week, grouped by that week's four-state weather classification.
    """
    chains = {"weekly": calculate_markov_matrix(
        weekly["weather"].tolist(), WEATHER_TYPES
    )}

    previous = hourly.iloc[:-1]
    following = hourly.iloc[1:]
    prev_states = previous["state"].to_numpy()
    next_states = following["state"].to_numpy()
    prev_weeks = previous["week_end"].to_numpy()
    next_weeks = following["week_end"].to_numpy()
    diffs = (hourly.index[1:].to_numpy() -
             hourly.index[:-1].to_numpy())
    eligible = ((prev_weeks == next_weeks) &
                (diffs >= np.timedelta64(0, "h")) &
                (diffs <= np.timedelta64(2, "h")))
    prev_states = prev_states[eligible]
    next_states = next_states[eligible]
    week_types = previous["weekly_weather"].to_numpy()[eligible]

    def counts_for(mask):
        return pd.crosstab(
            pd.Categorical(prev_states[mask], categories=ALL_HOURLY_STATES),
            pd.Categorical(next_states[mask], categories=ALL_HOURLY_STATES),
            dropna=False,
        ).reindex(index=ALL_HOURLY_STATES, columns=ALL_HOURLY_STATES,
                  fill_value=0).astype(float)

    # Bayesian-style smoothing prevents unobserved states from becoming
    # impossible; a global hourly matrix is the prior for sparse week types.
    global_counts = counts_for(np.ones(len(prev_states), dtype=bool))
    prevalence = hourly["state"].value_counts().reindex(
        ALL_HOURLY_STATES, fill_value=0).astype(float) + 0.01
    prevalence /= prevalence.sum()
    global_matrix = (global_counts + 0.1).div(
        global_counts.sum(axis=1) + 0.1 * len(ALL_HOURLY_STATES), axis=0
    )
    for state in ALL_HOURLY_STATES:
        if global_counts.loc[state].sum() == 0:
            global_matrix.loc[state] = prevalence.to_numpy()

    for weekly_type in WEATHER_TYPES:
        counts = counts_for(week_types == weekly_type)
        prior_strength = 10.0
        learned = (counts + prior_strength * global_matrix).div(
            counts.sum(axis=1) + prior_strength, axis=0
        )
        chains[weekly_type] = _favor_weekly_type(
            learned, weekly_type, preference
        )
    return chains


def _example_chains(preference):
    """Explicit illustrative offline chain, used ONLY when historical=False.

    Not empirical API-based probabilities. All nine hourly states remain
    possible and each week type remains eligible for the weekly chain.
    """
    weekly = pd.DataFrame([
        [0.65, 0.13, 0.02, 0.20],
        [0.18, 0.60, 0.03, 0.19],
        [0.23, 0.22, 0.35, 0.20],
        [0.16, 0.13, 0.01, 0.70],
    ], index=WEATHER_TYPES, columns=WEATHER_TYPES)
    chains = {"weekly": weekly}
    for weekly_type in WEATHER_TYPES:
        data = []
        for prev in ALL_HOURLY_STATES:
            row = np.ones(len(ALL_HOURLY_STATES), dtype=float)
            row[ALL_HOURLY_STATES.index(prev)] += 9.0  # time persistence
            row /= row.sum()
            data.append(row)
        matrix = pd.DataFrame(data, index=ALL_HOURLY_STATES,
                              columns=ALL_HOURLY_STATES)
        chains[weekly_type] = _favor_weekly_type(
            matrix, weekly_type, preference)
    return chains


def initialize_weather(seed=42, use_historical=True,
                       preferred_probability=PREFERRED_WEEK_TYPE_PROB,
                       initial_week=None, force_download=False):
    """Train five chains ONCE, retain all five internally, reset simulation.

    Nothing about the Markov matrices is returned to main. Historical mode
    downloads/caches Open-Meteo hourly weather observations and uses the
    most recent observed WEEK as the state preceding the simulation.

    For offline testing, use_historical=False selects explicit example odds.
    Do not interpret the offline example as historical weather probabilities.
    """
    global _chains, _generator, _weekly_current, _hourly_current, _training_summary
    if not 0 < preferred_probability < 1:
        raise ValueError("preferred_probability must be strictly between 0 and 1")
    if use_historical:
        hourly, weekly = get_historical_weather(force_download=force_download)
        weekly = label_weekly_weather(weekly)
        cutoffs = calibrate_hourly_cutoffs(hourly, weekly)
        hourly = label_hourly_weather(hourly, weekly, cutoffs)
        chains = _build_weather_chains(weekly, hourly, preferred_probability)
        last_week = str(weekly.iloc[-1]["weather"])
        summary = {
            "source": "historical Open-Meteo archive",
            "weekly_counts": weekly["weather"].value_counts().to_dict(),
            "hourly_counts": hourly["state"].value_counts().to_dict(),
            "cutoffs": cutoffs,
            "preferred_probability": preferred_probability,
        }
    else:
        chains = _example_chains(preferred_probability)
        last_week = "sunny"
        summary = {"source": "illustrative offline probabilities",
                   "preferred_probability": preferred_probability}

    if initial_week is not None:
        if initial_week not in WEATHER_TYPES:
            raise ValueError("initial_week must be one of " + str(WEATHER_TYPES))
        last_week = initial_week

    _chains = chains
    _generator = np.random.default_rng(seed)
    _weekly_current = last_week
    _hourly_current = None
    _training_summary = summary


def next_weekly_weather():
    """Advance ONLY the weekly Markov chain; return a single weekly type.

    Called at the beginning of each simulated 168-hour week. Current week
    remains fixed until main explicitly calls this function again.
    """
    global _weekly_current
    if _chains is None:
        raise RuntimeError("Call initialize_weather() before selecting weather")
    probabilities = _chains["weekly"].loc[
        _weekly_current, WEATHER_TYPES].to_numpy(dtype=float)
    _weekly_current = str(_generator.choice(WEATHER_TYPES, p=probabilities))
    return _weekly_current


def next_hourly_weather():
    """Advance the hourly chain conditioned on the CURRENT weekly type.

    Returns (hourly_weather, hourly_subtype), e.g. ('rainy','heavy').
    Uses the previous hourly state and the selected WEEK's 9x9 chain.
    The weekly weather is not changed by this call.
    """
    global _hourly_current
    if _chains is None:
        raise RuntimeError("Call initialize_weather() before selecting weather")
    matrix = _chains[_weekly_current]
    if _hourly_current is None:
        probabilities = matrix[ALL_HOURLY_STATES].mean(axis=0).to_numpy(dtype=float)
    else:
        probabilities = matrix.loc[
            _hourly_current, ALL_HOURLY_STATES].to_numpy(dtype=float)
    state = str(_generator.choice(ALL_HOURLY_STATES, p=probabilities))
    _hourly_current = state
    return tuple(state.split(":", 1))


def current_weather():
    """Return (weekly_type, hourly_type, hourly_subtype), with no matrices."""
    if _chains is None:
        raise RuntimeError("Call initialize_weather() before selecting weather")
    if _hourly_current is None:
        return _weekly_current, None, None
    hourly_type, subtype = _hourly_current.split(":", 1)
    return _weekly_current, hourly_type, subtype


def get_weather_summary():
    """Return diagnostic counts/cutoffs (never the matrices themselves)."""
    if _chains is None:
        raise RuntimeError("Call initialize_weather() first")
    return dict(_training_summary)


def simulate_weather(weeks=4, seed=42, use_historical=True):
    """Run a standalone example with 168 hourly selections per week."""
    initialize_weather(seed=seed, use_historical=use_historical)
    records = []
    for week in range(1, weeks + 1):
        weekly_type = next_weekly_weather()
        for hour in range(1, HOURS_IN_SIMULATED_WEEK + 1):
            hourly_type, subtype = next_hourly_weather()
            records.append({"week": week, "hour_in_week": hour,
                            "weekly_weather": weekly_type,
                            "hourly_weather": hourly_type, "subtype": subtype})
    return pd.DataFrame(records)


def cutoffs_table(cutoffs):
    return pd.DataFrame([
        {"measurement": "rainfall (wet hours)", "unit": "mm/hour",
         "threshold": "light rain maximum (inclusive)", "value": cutoffs["rain_medium_mm_per_hour"]},
        {"measurement": "rainfall (wet hours)", "unit": "mm/hour",
         "threshold": "medium rain maximum (inclusive)", "value": cutoffs["rain_heavy_mm_per_hour"]},
        {"measurement": "wind (dry hours)", "unit": "km/h",
         "threshold": "windy hour starts", "value": cutoffs["windy_hour_min_kmh"]},
        {"measurement": "wind (windy hours)", "unit": "km/h",
         "threshold": "windy medium starts", "value": cutoffs["wind_medium_kmh"]},
        {"measurement": "wind (windy hours)", "unit": "km/h",
         "threshold": "windy strong starts", "value": cutoffs["wind_strong_kmh"]},
        {"measurement": "humidity (sunny hours)", "unit": "%",
         "threshold": "sunny humid starts", "value": cutoffs["sunny_humid_pct"]},
    ])


def main():
    initialize_weather(seed=42, use_historical=True)
    print("Weather data source:", get_weather_summary()["source"])
    print("Hourly match preference:", PREFERRED_WEEK_TYPE_PROB)
    data = []
    for week in range(1, 5):
        weekly_type = next_weekly_weather()
        print(f"Week {week}: {weekly_type}")
        for hour in range(1, HOURS_IN_SIMULATED_WEEK + 1):
            hourly_type, subtype = next_hourly_weather()
            data.append((week, hour, weekly_type, hourly_type, subtype))
    result = pd.DataFrame(data, columns=["week", "hour", "weekly", "hourly", "subtype"])
    print(result.head(24).to_string(index=False))
    print("\nHourly weather counts grouped by weekly type:")
    print(pd.crosstab(result["weekly"], result["hourly"]).to_string())


if __name__ == "__main__":
    main()
