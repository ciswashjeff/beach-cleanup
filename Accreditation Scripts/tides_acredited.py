"""Tide accreditation test. No new functions defined here.
Place beside main_extended_grid.py, tideMovement.py, initial_beach_grid.py,
trashInfo.py and combined_weather_markov.py.
Requires: pip install matplotlib numpy pandas requests

Questions answered:
  - Are tides able to change the beach (and so the trash distribution)?
  - Are tides able to move trash?
  - Do tiles affect the movement of trash differently?
  - How often does the tide actually flood the beach with realistic weather?
"""
import copy
import random

import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap

import combined_weather_markov
import initial_beach_grid
import main_extended_grid
import tideMovement
import trashInfo

DELAY = 1.0              # seconds per scenario in the live view
ROWS, COLS = 12, 14      # small grid so the live view is easy to read
EXTRA_TRASH = 30         # trash added on top of the starting groups
TILE_TEST_PIECES = 500   # identical pieces per tile type in Part 2
REALISTIC_SEEDS = 5      # Part 3: number of 8-week weather runs
REALISTIC_WEEKS = 8

random.seed(12)
rng = random.Random(12)

# ---------------------------------------------------------------------------
# PART 1: live view. Same beach, one weather scenario per step.
# ---------------------------------------------------------------------------
originalTerrain, trashGrid, _zones = initial_beach_grid.createInitialGrid(
    ROWS, COLS, condition="shoreline", seed=42)
untouchedCopy = copy.deepcopy(originalTerrain)
elevation = tideMovement.create_elevation_grid(originalTerrain)
tideCap = main_extended_grid.maxWaterLevel(originalTerrain, elevation)
base = tideMovement.BASE_LEVEL

# Spread extra trash over water and land so every tile type has some.
for _ in range(EXTRA_TRASH):
    r, c = random.randrange(ROWS), random.randrange(COLS)
    material = random.choice((trashInfo.plastic, trashInfo.glass))
    trashGrid[r][c].append(trashInfo.trashInfo(material, trashInfo.free))

startPieces = sum(len(cell) for row in trashGrid for cell in row)
startMass = main_extended_grid.countTrash(trashGrid)
baselineWater = sum(t == "water" for row in originalTerrain for t in row)

# (label, weather details, what the tide SHOULD do: "same", "up", "down")
# Wind/pressure values are inside main_extended_grid.makeWeatherDetails() ranges, except
# the STRESS TEST, which uses the 68 km/h reference storm wind from
# tideMovement (outside the observed ranges, test only).
scenarios = [
    ("Calm (sunny)", {"type": "sunny", "severity": "dry", "wind_speed": 12.0,
                      "wind_direction": "NE", "pressure": 1017.0}, "same"),
    ("Rainy, heavy, NE", {"type": "rainy", "severity": "heavy", "wind_speed": 19.6,
                          "wind_direction": "NE", "pressure": 1013.5}, "same"),
    ("Windy N (onshore)", {"type": "windy", "severity": "medium", "wind_speed": 21.7,
                           "wind_direction": "N", "pressure": 1016.0}, "up"),
    ("Windy NE (onshore)", {"type": "windy", "severity": "strong", "wind_speed": 28.2,
                            "wind_direction": "NE", "pressure": 1015.1}, "up"),
    ("Windy E (no effect)", {"type": "windy", "severity": "strong", "wind_speed": 28.2,
                             "wind_direction": "E", "pressure": 1015.1}, "same"),
    ("Windy SW (offshore)", {"type": "windy", "severity": "strong", "wind_speed": 28.2,
                             "wind_direction": "SW", "pressure": 1015.1}, "down"),
    ("Windy S (offshore)", {"type": "windy", "severity": "strong", "wind_speed": 28.2,
                            "wind_direction": "S", "pressure": 1015.1}, "down"),
    ("Tropical NE (max in data)", {"type": "tropical", "severity": "tropical",
                                   "wind_speed": 34.32, "wind_direction": "NE",
                                   "pressure": 1011.45}, "up"),
    ("STRESS TEST: 68 km/h NE", {"type": "tropical", "severity": "tropical",
                                 "wind_speed": 68.0, "wind_direction": "NE",
                                 "pressure": 1000.0}, "up"),
    ("Calm again (recovery)", {"type": "sunny", "severity": "dry", "wind_speed": 12.0,
                               "wind_direction": "NE", "pressure": 1017.0}, "same"),
]

checks = []          # (description, passed)
results = []         # one summary row per scenario
plt.ion()
fig, ax = plt.subplots(figsize=(8, 7))
fig.subplots_adjust(bottom=0.08, top=0.86)

for step, (label, weather, expected) in enumerate(scenarios):
    rawLevel = tideMovement.water_level(weather)
    level = min(rawLevel, tideCap)          # same cap main_extended_grid.py uses
    terrain = tideMovement.update_tides_grid(originalTerrain, elevation, level)
    water = sum(t == "water" for row in terrain for t in row)

    # The tide update itself must not touch trash.
    piecesAfterTide = sum(len(cell) for row in trashGrid for cell in row)
    checks.append((f"{label}: tide update leaves trash untouched",
                   piecesAfterTide == startPieces))

    if expected == "same":
        checks.append((f"{label}: water level stays at base ({base} ft)",
                       abs(rawLevel - base) < 1e-9))
    elif expected == "up":
        checks.append((f"{label}: water level rises", rawLevel > base))
    else:
        checks.append((f"{label}: water level drops", rawLevel < base))
    checks.append((f"{label}: level never below MLLW (0 ft)", rawLevel >= 0))
    checks.append((f"{label}: top dry-sand row stays dry",
                   all(terrain[r][c] != "water"
                       for r in range(ROWS) for c in range(COLS)
                       if originalTerrain[r][c] == "dry_sand"
                       and elevation[r][c] > tideCap)))

    # Trash on tiles whose type changed because of the tide.
    changedTiles = [(r, c) for r in range(ROWS) for c in range(COLS)
                    if terrain[r][c] != originalTerrain[r][c]]
    trashOnChanged = sum(len(trashGrid[r][c]) for r, c in changedTiles)

    # Now let the existing transport move trash on the tide-updated terrain.
    before = {id(p): (r, c) for r in range(ROWS) for c in range(COLS)
              for p in trashGrid[r][c]}
    trashGrid = main_extended_grid.moveTrash(trashGrid, terrain, weather, rng)
    moved = sum(1 for r in range(ROWS) for c in range(COLS)
                for p in trashGrid[r][c] if before[id(p)] != (r, c))

    results.append((label, rawLevel, level, water, len(changedTiles), trashOnChanged, moved))

    # Draw the beach and the trash.
    ax.clear()
    ax.imshow([[main_extended_grid.TERRAIN_TYPES.index(t) for t in row] for row in terrain],
              cmap=ListedColormap(main_extended_grid.TERRAIN_COLORS), vmin=0, vmax=3,
              interpolation="nearest")
    for r, c in changedTiles:
        ax.add_patch(plt.Rectangle((c - 0.5, r - 0.5), 1, 1, fill=False,
                                   edgecolor="black", linewidth=1.5, linestyle="--"))
    for material, marker, color in (("Plastic", "o", "#bf3126"), ("Glass", "s", "#542f98")):
        for r in range(ROWS):
            for c in range(COLS):
                count = sum(p["material"] == material for p in trashGrid[r][c])
                if count:
                    ax.scatter(c + (0.18 if material == "Glass" else -0.18), r,
                               marker=marker, c=color, s=25 + 16 * min(count, 8),
                               edgecolors="white", linewidths=0.4)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_title(f"Tide Accreditation — Step {step + 1}/{len(scenarios)}: {label}")
    fig.suptitle(
        f"Water level: {rawLevel:.2f} ft (base {base} ft, used {level:.2f} ft)  |  "
        f"water tiles: {water} (normal {baselineWater})\n"
        f"Tiles changed by tide (dashed): {len(changedTiles)}  |  "
        f"trash on them: {trashOnChanged}  |  pieces moved this step: {moved}",
        fontsize=10, y=0.99)
    fig.text(0.5, 0.03, "Blue water · tan wet sand · light dry sand · green dirt · "
             "red ● plastic · purple ■ glass", ha="center", fontsize=9)
    plt.pause(DELAY)

checks.append(("Original terrain grid never modified", originalTerrain == untouchedCopy))
checks.append(("Back to calm: beach returns to normal",
               results[-1][3] == baselineWater and results[-1][4] == 0))
endPieces = sum(len(cell) for row in trashGrid for cell in row)
checks.append(("Trash conserved through tides + movement (pieces and kg)",
               endPieces == startPieces
               and abs(main_extended_grid.countTrash(trashGrid) - startMass) < 1e-9))
plt.ioff()

# ---------------------------------------------------------------------------
# PART 2: do tiles affect trash movement? Same pieces, same weather, same
# random numbers; only the tile type under the trash changes.
# ---------------------------------------------------------------------------
tileWeather = {"type": "windy", "severity": "medium", "wind_speed": 21.0,
               "wind_direction": "NE", "pressure": 1016.0}
random.seed(7)
testPieces = [trashInfo.trashInfo(trashInfo.plastic, trashInfo.free)
              for _ in range(TILE_TEST_PIECES)]
tileMoved = {}
for tile in main_extended_grid.TERRAIN_TYPES:
    tinyTerrain = [[tile] * 3 for _ in range(3)]
    tinyTrash = [[[] for _ in range(3)] for _ in range(3)]
    tinyTrash[1][1] = list(testPieces)
    tinyTrash = main_extended_grid.moveTrash(tinyTrash, tinyTerrain, tileWeather, random.Random(99))
    tileMoved[tile] = 100 * (TILE_TEST_PIECES - len(tinyTrash[1][1])) / TILE_TEST_PIECES
checks.append(("Tiles affect movement: water > dry sand > wet sand > dirt",
               tileMoved["water"] > tileMoved["dry_sand"] > tileMoved["wet_sand"]
               > tileMoved["dirt"]))

# ---------------------------------------------------------------------------
# PART 3: with REALISTIC weather (same as main_extended_grid.py), how often does the tide
# change the full-size beach?
# ---------------------------------------------------------------------------
fullTerrain, _trash, _zones = initial_beach_grid.createInitialGrid(
    main_extended_grid.ROWS, main_extended_grid.COLS, condition="shoreline", seed=main_extended_grid.SEED)
fullElevation = tideMovement.create_elevation_grid(fullTerrain)
fullCap = main_extended_grid.maxWaterLevel(fullTerrain, fullElevation)
fullBaseWater = sum(t == "water" for row in fullTerrain for t in row)
firstSandLevel = min(fullElevation[r][c] for r in range(main_extended_grid.ROWS)
                     for c in range(main_extended_grid.COLS) if fullTerrain[r][c] != "water")

# main_extended_grid also floods a hidden border around the beach with the
# SAME water level. Check that the visible part of that combined grid floods
# exactly like the visible beach, so there is no mismatch at the seam.
border = main_extended_grid.EXTERNAL_BORDER
hiddenTerrain, hiddenTrash = main_extended_grid.createExternalGrid(fullTerrain, random.Random(1))
combinedTerrain, _combinedTrash = main_extended_grid.mergeGrids(
    fullTerrain, [[[] for _ in row] for row in fullTerrain], hiddenTerrain, hiddenTrash)
combinedElevation = tideMovement.create_elevation_grid(combinedTerrain)
seamMatches = True
for testLevel in (0.6, base, 1.7, 3.0, fullCap):
    visible = tideMovement.update_tides_grid(fullTerrain, fullElevation, testLevel)
    combined = tideMovement.update_tides_grid(combinedTerrain, combinedElevation, testLevel)
    centre = [row[border:border + main_extended_grid.COLS]
              for row in combined[border:border + main_extended_grid.ROWS]]
    seamMatches = seamMatches and centre == visible
checks.append(("Hidden border floods the same way as the visible beach", seamMatches))

hoursTotal = hoursFlooded = hoursPulledBack = 0
maxLevelByType = {}
for seed in range(1, REALISTIC_SEEDS + 1):
    combined_weather_markov.initialize_weather(
        seed=seed, use_historical=main_extended_grid.USE_HISTORICAL_WEATHER)
    weatherRng = random.Random(seed)
    for week in range(REALISTIC_WEEKS):
        combined_weather_markov.next_weekly_weather()
        for hour in range(main_extended_grid.HOURS_PER_WEEK):
            kind, severity = combined_weather_markov.next_hourly_weather()
            details = main_extended_grid.makeWeatherDetails(kind, severity, weatherRng)
            level = min(tideMovement.water_level(details), fullCap)
            maxLevelByType[kind] = max(level, maxLevelByType.get(kind, 0.0))
            water = sum(t == "water" for row in tideMovement.update_tides_grid(
                fullTerrain, fullElevation, level) for t in row)
            hoursTotal += 1
            hoursFlooded += water > fullBaseWater
            hoursPulledBack += water < fullBaseWater

# ---------------------------------------------------------------------------
# REPORT
# ---------------------------------------------------------------------------
print("\nPART 1 — scenarios (small grid)")
print(f"{'Scenario':28} {'level ft':>8} {'water':>6} {'changed':>8} "
      f"{'trash on changed':>17} {'moved':>6}")
for label, rawLevel, level, water, changed, onChanged, moved in results:
    print(f"{label:28} {rawLevel:8.2f} {water:6} {changed:8} {onChanged:17} {moved:6}")

print("\nPART 2 — % of identical plastic pieces moved in one hour, by tile")
for tile, pct in tileMoved.items():
    print(f"  {tile:9} {pct:5.1f}%")

print(f"\nPART 3 — realistic weather, {REALISTIC_SEEDS} seeds x {REALISTIC_WEEKS} weeks "
      f"({'historical' if main_extended_grid.USE_HISTORICAL_WEATHER else 'offline example'} weather)")
print(f"  First sand row sits at {firstSandLevel:.2f} ft; base water {base} ft")
print(f"  Highest water level by weather type: "
      + ", ".join(f"{k} {v:.2f} ft" for k, v in sorted(maxLevelByType.items())))
print(f"  Hours beach flooded beyond normal: {hoursFlooded} / {hoursTotal} "
      f"({100 * hoursFlooded / hoursTotal:.1f}%)")
print(f"  Hours water pulled back (seabed uncovered): {hoursPulledBack} / {hoursTotal} "
      f"({100 * hoursPulledBack / hoursTotal:.1f}%)")

print("\nCHECKS")
for description, passed in checks:
    print(f"  [{'PASS' if passed else 'FAIL'}] {description}")
print(f"\n{sum(p for _, p in checks)} / {len(checks)} checks passed")
plt.show()