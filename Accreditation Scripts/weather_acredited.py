"""Weather accreditation test. No new functions defined here.
Place beside main_extended_grid.py, combined_weather_markov.py,
tideMovement.py, initial_beach_grid.py, trashInfo.py and
virginia_key_hourly_2016_2025.csv (the real weather CSV).
Requires: pip install matplotlib numpy pandas requests

QUESTION 1: Does our simulated weather look like the real Virginia Key
            weather in the CSV? (how often each weather type happens, and
            how strong the wind is in each weather type, over RUNS runs)
QUESTION 2: Does the same trash move differently in each type of weather?
"""
import random

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import ListedColormap

import combined_weather_markov
import initial_beach_grid
import main_extended_grid
import tideMovement
import trashInfo

SEED = 42
RUNS = 4000         # Question 1: one run = one simulated week (168 hours).
                    # 4000 runs take about 3-4 minutes; use 500 while testing.
TOLERANCE = 10      # simulation counts as "close" if within 10 percentage points
HOURS = 72          # Question 2: hours of trash movement for each weather type
EXTRA_TRASH = 200   # Question 2: pieces spread over the beach
DELAY = 0.05        # seconds per hour in the live view
WEATHER_TYPES = ["sunny", "rainy", "windy", "tropical"]

# ===========================================================================
# QUESTION 1: simulated weather vs the real CSV
# ===========================================================================

# Real weather: read the CSV and label each week and hour with the weather
# module's own rules (so both sides use the same definitions).
realHours, realWeeks = combined_weather_markov.get_historical_weather()
realWeeks = combined_weather_markov.label_weekly_weather(realWeeks)
cutoffs = combined_weather_markov.calibrate_hourly_cutoffs(realHours, realWeeks)
realHours = combined_weather_markov.label_hourly_weather(realHours, realWeeks, cutoffs)

# Simulated weather: RUNS runs of one week each, made the way main_extended_grid
# does it (weekly weather, then hourly weather, then makeWeatherDetails()).
# The weeks follow one another, like the weeks of a long simulation.
combined_weather_markov.initialize_weather(seed=SEED, use_historical=True)
detailsRng = random.Random(SEED)
simWeeks = []                                     # weekly type of each run
simHours = []                                     # hourly type of every hour
simWind = {w: [] for w in WEATHER_TYPES}          # every hourly wind, by type
runAverageWind = {w: [] for w in WEATHER_TYPES}   # one average per run, by type
for run in range(1, RUNS + 1):
    simWeeks.append(combined_weather_markov.next_weekly_weather())
    windThisRun = {w: [] for w in WEATHER_TYPES}
    for hour in range(main_extended_grid.HOURS_PER_WEEK):
        weatherType, subtype = combined_weather_markov.next_hourly_weather()
        details = main_extended_grid.makeWeatherDetails(weatherType, subtype, detailsRng)
        simHours.append(weatherType)
        simWind[weatherType].append(details["wind_speed"])
        windThisRun[weatherType].append(details["wind_speed"])
    for w in WEATHER_TYPES:
        if windThisRun[w]:          # skip types that did not happen in this run
            runAverageWind[w].append(np.mean(windThisRun[w]))
    if run % 500 == 0:
        print(f"  weather runs finished: {run}/{RUNS}")

# Percent of weeks and hours that are each weather type.
realWeekPct = {w: 100 * (realWeeks["weather"] == w).mean() for w in WEATHER_TYPES}
simWeekPct = {w: 100 * simWeeks.count(w) / len(simWeeks) for w in WEATHER_TYPES}
realHourPct = {w: 100 * (realHours["hour_weather"] == w).mean() for w in WEATHER_TYPES}
simHourPct = {w: 100 * simHours.count(w) / len(simHours) for w in WEATHER_TYPES}

# Bar chart: real (blue) next to simulated (orange).
fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
x = np.arange(len(WEATHER_TYPES))
for ax, real, sim, title in ((axes[0], realWeekPct, simWeekPct, "% of WEEKS"),
                             (axes[1], realHourPct, simHourPct, "% of HOURS")):
    ax.bar(x - 0.2, [real[w] for w in WEATHER_TYPES], 0.4, label="Real (CSV)", color="#4C78A8")
    ax.bar(x + 0.2, [sim[w] for w in WEATHER_TYPES], 0.4, label="Simulation", color="#F58518")
    ax.set_xticks(x, WEATHER_TYPES)
    ax.set_title(title)
    ax.legend()
fig.suptitle("Question 1: does simulated weather match real Virginia Key weather (2016-2025)?")
fig.tight_layout()
fig.savefig("weather_vs_csv.png", dpi=130)

# Wind speed per weather type: real hours vs simulated runs.
MIN_RUNS = 30   # fewer runs than this with a weather type = not enough data
windRows = {}
for w in WEATHER_TYPES:
    real = realHours.loc[realHours["hour_weather"] == w, "wind_speed_10m"]
    windRows[w] = {
        "realAvg": real.mean(), "realP95": real.quantile(0.95), "realMax": real.max(),
        "runs": len(runAverageWind[w]),
        "simAvg": np.mean(runAverageWind[w]) if runAverageWind[w] else np.nan,
        "low": np.percentile(runAverageWind[w], 2.5) if runAverageWind[w] else np.nan,
        "high": np.percentile(runAverageWind[w], 97.5) if runAverageWind[w] else np.nan,
        "simMax": max(simWind[w]) if simWind[w] else np.nan,
    }

# Chart: left = spread of hourly wind, right = run averages vs real average.
windFig, windAxes = plt.subplots(1, 2, figsize=(13, 5))
x = np.arange(len(WEATHER_TYPES))
realBoxes = windAxes[0].boxplot(
    [realHours.loc[realHours["hour_weather"] == w, "wind_speed_10m"] for w in WEATHER_TYPES],
    positions=x - 0.2, widths=0.35, whis=(5, 95), showfliers=False, patch_artist=True,
    medianprops={"color": "black"})
simBoxes = windAxes[0].boxplot(
    [simWind[w] if simWind[w] else [np.nan] for w in WEATHER_TYPES],
    positions=x + 0.2, widths=0.35, whis=(5, 95), showfliers=False, patch_artist=True,
    medianprops={"color": "black"})
for box in realBoxes["boxes"]:
    box.set_facecolor("#4C78A8")
for box in simBoxes["boxes"]:
    box.set_facecolor("#F58518")
windAxes[0].scatter(x - 0.2, [windRows[w]["realMax"] for w in WEATHER_TYPES], marker="^",
                    color="#4C78A8", label="Real strongest hour")
windAxes[0].scatter(x + 0.2, [windRows[w]["simMax"] for w in WEATHER_TYPES], marker="^",
                    color="#F58518", label="Sim strongest hour")
windAxes[0].legend([realBoxes["boxes"][0], simBoxes["boxes"][0]], ["Real (CSV)", "Simulation"],
                   loc="upper left")
windAxes[0].set_xticks(x, WEATHER_TYPES)
windAxes[0].set_ylabel("Wind speed (km/h)")
windAxes[0].set_title("Hourly wind (box = middle 50%, lines = 5th-95th, ▲ = strongest)")
windAxes[1].errorbar(x, [windRows[w]["simAvg"] for w in WEATHER_TYPES],
                     yerr=[[windRows[w]["simAvg"] - windRows[w]["low"] for w in WEATHER_TYPES],
                           [windRows[w]["high"] - windRows[w]["simAvg"] for w in WEATHER_TYPES]],
                     fmt="o", color="#F58518", capsize=8, label=f"Simulation: middle 95% of runs")
windAxes[1].scatter(x, [windRows[w]["realAvg"] for w in WEATHER_TYPES], marker="D", s=60,
                    color="#4C78A8", zorder=3, label="Real average (CSV)")
windAxes[1].set_xticks(x, [f"{w}\n({windRows[w]['runs']} runs)" for w in WEATHER_TYPES])
windAxes[1].set_ylabel("Average wind speed (km/h)")
windAxes[1].set_title(f"Average wind per run ({RUNS} runs) vs real average")
windAxes[1].legend()
windFig.suptitle("Question 1: wind speed by weather type, simulation vs real CSV")
windFig.tight_layout()
windFig.savefig("weather_wind_vs_csv.png", dpi=130)

# ===========================================================================
# QUESTION 2: same trash, four weather types
# Every weather type starts with the SAME beach and the SAME trash. Each hour
# we get wind/pressure from makeWeatherDetails(), update the tide, and move
# the trash with main_extended_grid.moveTrash(). Only the weather is different.
# ===========================================================================
terrain0, startTrash, _zones = initial_beach_grid.createInitialGrid(
    main_extended_grid.ROWS, main_extended_grid.COLS, condition="shoreline",
    seed=main_extended_grid.SEED)
rows, cols = len(terrain0), len(terrain0[0])
elevation = tideMovement.create_elevation_grid(terrain0)
tideCap = main_extended_grid.maxWaterLevel(terrain0, elevation)

random.seed(3)
for _ in range(EXTRA_TRASH):
    r, c = random.randrange(rows), random.randrange(cols)
    material = random.choice((trashInfo.plastic, trashInfo.glass))
    startTrash[r][c].append(trashInfo.trashInfo(material, trashInfo.free))
startPieces = sum(len(cell) for row in startTrash for cell in row)
startMass = main_extended_grid.countTrash(startTrash)
startInWater = sum(len(startTrash[r][c]) for r in range(rows) for c in range(cols)
                   if terrain0[r][c] == "water")

# One copy of everything per weather type.
grids = {w: [[list(cell) for cell in row] for row in startTrash] for w in WEATHER_TYPES}
terrains = {w: terrain0 for w in WEATHER_TYPES}
weatherRng = {w: random.Random(100) for w in WEATHER_TYPES}
moveRng = {w: random.Random(200) for w in WEATHER_TYPES}
tilesMoved = {w: 0 for w in WEATHER_TYPES}

plt.ion()
liveFig, liveAxes = plt.subplots(2, 2, figsize=(13, 8))
for hour in range(1, HOURS + 1):
    for weather in WEATHER_TYPES:
        # This hour's weather details and tide, like main_extended_grid.
        subtype = weatherRng[weather].choice(combined_weather_markov.SUBTYPES[weather])
        details = main_extended_grid.makeWeatherDetails(weather, subtype, weatherRng[weather])
        level = min(tideMovement.water_level(details), tideCap)
        terrains[weather] = tideMovement.update_tides_grid(terrain0, elevation, level)

        # Move the trash and count how many tiles the pieces moved.
        piecesBefore = sum(len(cell) for row in grids[weather] for cell in row)
        before = {id(p): (r, c) for r in range(rows) for c in range(cols)
                  for p in grids[weather][r][c]}
        grids[weather] = main_extended_grid.moveTrash(
            grids[weather], terrains[weather], details, moveRng[weather])
        for r in range(rows):
            for c in range(cols):
                for p in grids[weather][r][c]:
                    tilesMoved[weather] += abs(before[id(p)][0] - r) + abs(before[id(p)][1] - c)

    # Draw all four beaches.
    for ax, weather in zip(liveAxes.flat, WEATHER_TYPES):
        ax.clear()
        ax.imshow([[main_extended_grid.TERRAIN_TYPES.index(t) for t in row]
                   for row in terrains[weather]],
                  cmap=ListedColormap(main_extended_grid.TERRAIN_COLORS), vmin=0, vmax=3,
                  interpolation="nearest")
        for material, marker, color in (("Plastic", "o", "#bf3126"), ("Glass", "s", "#542f98")):
            spots = [(r, c) for r in range(rows) for c in range(cols)
                     if any(p["material"] == material for p in grids[weather][r][c])]
            if spots:
                ax.scatter([c for r, c in spots], [r for r, c in spots], marker=marker,
                           c=color, s=20, edgecolors="white", linewidths=0.3)
        ax.set_xticks([])
        ax.set_yticks([])
        ax.set_title(f"{weather.upper()}: average tiles moved per piece = "
                     f"{tilesMoved[weather] / startPieces:.1f}", fontsize=10)
    liveFig.suptitle(f"Question 2: same trash, different weather. Hour {hour}/{HOURS}  "
                     f"(red ● plastic, purple ■ glass)", fontsize=12)
    plt.pause(DELAY)
plt.ioff()

endInWater = {w: sum(len(grids[w][r][c]) for r in range(rows) for c in range(cols)
                     if terrain0[r][c] == "water") for w in WEATHER_TYPES}
avgMoved = {w: tilesMoved[w] / startPieces for w in WEATHER_TYPES}

# ===========================================================================
# CHECKS
# ===========================================================================
checks = [
    (f"Q1: % of WEEKS of each weather type is within {TOLERANCE} points of the CSV",
     "PASS" if all(abs(simWeekPct[w] - realWeekPct[w]) <= TOLERANCE for w in WEATHER_TYPES)
     else "FAIL"),
    (f"Q1: % of HOURS of each weather type is within {TOLERANCE} points of the CSV",
     "PASS" if all(abs(simHourPct[w] - realHourPct[w]) <= TOLERANCE for w in WEATHER_TYPES)
     else "FAIL"),
]
for w in WEATHER_TYPES:
    row = windRows[w]
    if row["runs"] < MIN_RUNS:
        status = "NOT ENOUGH DATA"
    elif row["low"] <= row["realAvg"] <= row["high"]:
        status = "PASS"
    else:
        status = "FAIL"
    checks.append((f"Q1: {w} real average wind ({row['realAvg']:.1f} km/h) is inside the "
                   f"middle 95% of simulated runs", status))
checks.append(("Q1: simulated wind reaches the real 95th percentile in every weather type",
               "PASS" if all(windRows[w]["simMax"] >= windRows[w]["realP95"]
                             for w in WEATHER_TYPES if windRows[w]["runs"] >= MIN_RUNS)
               else "FAIL"))
checks.append(("Q2: no trash is lost or created in any weather",
               "PASS" if all(sum(len(cell) for row in grids[w] for cell in row) == startPieces
                             and abs(main_extended_grid.countTrash(grids[w]) - startMass) < 1e-9
                             for w in WEATHER_TYPES) else "FAIL"))
checks.append(("Q2: sunny moves trash the least, tropical moves it the most",
               "PASS" if min(avgMoved, key=avgMoved.get) == "sunny"
               and max(avgMoved, key=avgMoved.get) == "tropical" else "FAIL"))

# ===========================================================================
# REPORT
# ===========================================================================
print(f"\nQUESTION 1a: how often each weather happens ({len(realWeeks)} real weeks, "
      f"{RUNS} simulated weeks)")
print(f"{'':10} {'% of weeks':>22} {'% of hours':>22}")
print(f"{'weather':10} {'real':>7} {'sim':>7} {'diff':>6} {'real':>7} {'sim':>7} {'diff':>6}")
for w in WEATHER_TYPES:
    print(f"{w:10} {realWeekPct[w]:7.1f} {simWeekPct[w]:7.1f} "
          f"{simWeekPct[w] - realWeekPct[w]:+6.1f} {realHourPct[w]:7.1f} "
          f"{simHourPct[w]:7.1f} {simHourPct[w] - realHourPct[w]:+6.1f}")

print(f"\nQUESTION 1b: wind speed (km/h) by weather type, {RUNS} runs")
print(f"{'weather':10} {'real avg':>9} {'sim avg':>8} {'middle 95% of runs':>19} "
      f"{'runs':>6} {'real max':>9} {'sim max':>8}")
for w in WEATHER_TYPES:
    row = windRows[w]
    print(f"{w:10} {row['realAvg']:9.1f} {row['simAvg']:8.1f} "
          f"{row['low']:9.1f} - {row['high']:<7.1f} {row['runs']:6} "
          f"{row['realMax']:9.1f} {row['simMax']:8.1f}")
print("Simulated wind is drawn only from the middle 50% of the real data "
      "(25th-75th percentile), so the strongest real winds never happen.")

print(f"\nQUESTION 2: same {startPieces} pieces of trash, {HOURS} hours in each weather")
print(f"{'weather':10} {'avg tiles moved':>16} {'pieces in water':>16}")
print(f"{'(start)':10} {'':>16} {startInWater:>16}")
for w in WEATHER_TYPES:
    print(f"{w:10} {avgMoved[w]:16.1f} {endInWater[w]:>16}")

print("\nCHECKS")
for description, status in checks:
    print(f"  [{status}] {description}")
print(f"\n{sum(status == 'PASS' for _, status in checks)} / {len(checks)} checks passed")
print("Saved charts: weather_vs_csv.png, weather_wind_vs_csv.png")
plt.show()