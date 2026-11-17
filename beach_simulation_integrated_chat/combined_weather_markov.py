"""Learn weekly weather Markov chains from historical Virginia Key data,
then simulate weather types and their subtypes for future weeks.

Install dependencies: pip install numpy pandas requests
Run: python combined_weather_markov.py
"""

import numpy as np
import pandas as pd
import requests

# Weather categories and their severity categories, from weather.py.
WEATHER_TYPES = ["rainy", "windy", "tropical", "sunny"]
SEVERITY_TYPES = {
    "rainy": ["light", "medium", "heavy"],
    "windy": ["light", "medium", "strong"],
    "sunny": ["dry", "humid"],
    "tropical": ["tropical"],  # Tropical weather has preset attributes.
}

# Optional: add dates of known tropical-event weeks (the Sunday ending
# each Monday-Sunday week) using independent storm records.
# Example format: TROPICAL_WEEKS = {"YYYY-MM-DD", "YYYY-MM-DD"}
TROPICAL_WEEKS = set()


def get_historical_weather():
    """Download daily records and aggregate complete Monday-Sunday weeks."""
    url = "https://archive-api.open-meteo.com/v1/archive"
    params = {
        "latitude": 25.731,
        "longitude": -80.162,
        "start_date": "2016-01-01",
        "end_date": "2025-12-31",
        "daily": [
            "precipitation_sum",
            "wind_speed_10m_max",
            "relative_humidity_2m_mean",
        ],
        "wind_speed_unit": "kmh",
        "timezone": "America/New_York",
    }

    response = requests.get(url, params=params, timeout=90)
    response.raise_for_status()
    payload = response.json()
    if "daily" not in payload:
        raise ValueError(f"Weather API response has no 'daily' data: {payload}")

    daily = pd.DataFrame(payload["daily"])
    daily["time"] = pd.to_datetime(daily["time"])
    daily = daily.set_index("time").sort_index()

    weekly = daily.resample("W-SUN").agg({
        "precipitation_sum": "sum",
        "wind_speed_10m_max": "max",
        "relative_humidity_2m_mean": "mean",
    })

    # Exclude partial first and last weeks, as in weatherWithAPI.py.
    counts = daily.resample("W-SUN").size()
    return weekly.loc[counts == 7].dropna()


def classify_weather(row, tropical=False):
    """Use the thresholds and rainy > windy > sunny order in weatherWithAPI.py."""
    rain = row["precipitation_sum"]
    wind = row["wind_speed_10m_max"]
    humidity = row["relative_humidity_2m_mean"]

    if tropical:
        return "tropical", "tropical"
    if rain >= 10:
        if rain < 25:
            return "rainy", "light"
        if rain < 75:
            return "rainy", "medium"
        return "rainy", "heavy"
    if wind >= 35:
        if wind < 45:
            return "windy", "light"
        if wind < 60:
            return "windy", "medium"
        return "windy", "strong"
    return "sunny", ("humid" if humidity >= 70 else "dry")


def calculate_markov_matrix(states, labels, alpha=0.1):
    """Estimate P(next_state | current_state) with light smoothing.

    A state with no observed outgoing transitions falls back to the
    empirical prevalence of the labels in the history, not an NaN row.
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


def build_weather_markov_chains(weekly, tropical_weeks=None):
    """Build weather + per-weather severity chains from classified weeks."""
    tropical_weeks = set(tropical_weeks or [])
    data = weekly.copy()
    if data.empty:
        raise ValueError("No complete historical weeks are available.")

    labels = [
        classify_weather(row, date.strftime("%Y-%m-%d") in tropical_weeks)
        for date, row in data.iterrows()
    ]
    data["weather"] = [weather for weather, severity in labels]
    data["severity"] = [severity for weather, severity in labels]

    # Include only weather types actually observed. Without independently
    # identified tropical weeks, the API cannot train a tropical transition.
    active_weather_types = [
        weather for weather in WEATHER_TYPES if (data["weather"] == weather).any()
    ]
    weather_matrix = calculate_markov_matrix(
        data["weather"].tolist(), active_weather_types
    )

    severity_matrices = {}
    for weather in active_weather_types:
        if weather == "tropical":
            continue  # Tropical severity is fixed, so it needs no chain.
        severities = data.loc[data["weather"] == weather, "severity"].tolist()
        severity_matrices[weather] = calculate_markov_matrix(
            severities, SEVERITY_TYPES[weather]
        )

    return data, weather_matrix, severity_matrices


def next_weather(current_weather, previous_severities,
                 weather_matrix, severity_matrices, rng=None):
    """Draw the next weather type, then its severity; return both.

    previous_severities is updated in place. The severity chain remembers
    the previous occurrence of that weather type, as in weather.py.
    """
    if rng is None:
        rng = np.random.default_rng()

    if current_weather not in weather_matrix.index:
        raise ValueError(
            f"Weather {current_weather!r} not in trained states: "
            f"{list(weather_matrix.index)}"
        )

    # First Markov chain: weather type based on previous week's type.
    new_weather = rng.choice(
        weather_matrix.columns.to_list(),
        p=weather_matrix.loc[current_weather].to_numpy(dtype=float),
    )

    if new_weather == "tropical":
        return new_weather, "tropical"

    # Second Markov chain: severity based on the last occurrence
    # of this particular weather type.
    severities = SEVERITY_TYPES[new_weather]
    previous = previous_severities.get(new_weather)
    if previous is None:
        # Keep the original weather.py behavior for a first occurrence.
        new_severity = rng.choice(severities)
    else:
        new_severity = rng.choice(
            severities,
            p=severity_matrices[new_weather].loc[previous].to_numpy(dtype=float),
        )

    previous_severities[new_weather] = new_severity
    return new_weather, new_severity


def simulate_weather(weeks, initial_weather, weather_matrix,
                     severity_matrices, seed=42):
    """Generate future weekly conditions; download the data only once."""
    rng = np.random.default_rng(seed)
    current_weather = initial_weather
    previous_severities = {}
    records = []

    for week in range(1, weeks + 1):
        current_weather, severity = next_weather(
            current_weather, previous_severities,
            weather_matrix, severity_matrices, rng,
        )
        records.append({
            "week": week,
            "weather": current_weather,
            "severity": severity,
        })

    return pd.DataFrame(records)


def main():
    weekly_data = get_historical_weather()
    classified_data, weather_matrix, severity_matrices = (
        build_weather_markov_chains(weekly_data, TROPICAL_WEEKS)
    )

    print("WEATHER TRANSITION MATRIX (learned from historical records)")
    print(weather_matrix.round(3))
    for weather, matrix in severity_matrices.items():
        print(f"\n{weather.upper()} SEVERITY TRANSITION MATRIX")
        print(matrix.round(3))

    if "tropical" not in weather_matrix.index:
        print("\nNOTE: No tropical weeks were labeled. Tropical weather cannot")
        print("be simulated until historical tropical weeks are supplied.")

    # Start from the last observed week's weather type.
    initial_weather = classified_data.iloc[-1]["weather"]
    result = simulate_weather(
        weeks=20,
        initial_weather=initial_weather,
        weather_matrix=weather_matrix,
        severity_matrices=severity_matrices,
        seed=42,
    )

    print("\nSIMULATED WEATHER FOR THE NEXT 20 WEEKS")
    print(result.to_string(index=False))


if __name__ == "__main__":
    main()
