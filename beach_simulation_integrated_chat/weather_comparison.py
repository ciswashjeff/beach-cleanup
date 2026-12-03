"""Compare four fixed weekly weather regimes using the existing beach model.
Run: python weather_comparison.py (independent settings; no main.py import).
Use --hours 24 --offline for a quick test; --no-animation for a static image.
The weekly regime is fixed, but the original conditional hourly Markov chain
still permits all nine hourly states (70% preferred type by default).
"""
import argparse
from matplotlib.widgets import Slider, RadioButtons
from collections import Counter
import math
import random

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.animation import FuncAnimation
from matplotlib.colors import ListedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from scipy.stats import kruskal

import cleaners
import combined_weather_markov
import initial_beach_grid
import People_trash
import tideMovement
import oceanMovement
import trashInfo

# -------------------- USER-EDITABLE EXPERIMENT SETTINGS --------------------
ANIMATION_INTERVAL_MS = 60

CLEANER_CAPACITY = 22.68  # kg; preserves the existing cleaner module default
CLEANER_COUNT = 3
CLEANER_DAYS = 30       # How frequently the cleaners clean the beach
CLEANER_HOURS = 8
CLEANER_INTERVAL = CLEANER_DAYS * 24 * 60  # In minutes
CLEANER_DURATION = CLEANER_HOURS * 60
CLEANER_MINUTES = 15
CLEANER_VISION = 5

DISPLAY_EVERY_HOURS = 1

# Number of hidden tiles around each edge of the displayed beach.
EXTERNAL_BORDER = 5

# Extra physical trash pieces seeded into the hidden perimeter.
EXTERNAL_STARTING_PIECES = 50

HOURS_PER_WEEK = 168    # Seven days x 24 hours

KEEP_DRY_SAND_ROWS = 1  # Most-inland dry-sand rows that never flood

LITTER_MINUTES = 60     # Littering check interval

MAX_HOURS = None        # None = all weeks

OCEAN_DEPTH_LEVELS = 4
OCEAN_LOCKED_DEPTH = 2  # Depth 2 and deeper cannot rise
# Illustrative probabilities per update, not calibrated field measurements.
BURIAL_PROBABILITY = {"dry_sand": 0.05, "wet_sand": 0.10}
OCEAN_ENTRY_PROBABILITY = 0.15  # multiplied by existing material buoyancy factor

PEOPLE_COUNT = 12
PEOPLE_MINUTES = 5

ROWS, COLS = 40, 50

SEED = 42
SHOW_ANIMATION = True

TRASH_MINUTES = 60

USE_HISTORICAL_WEATHER = True  # Downloads Open-Meteo records at runtime

WEATHER_MINUTES = 60

# Weekly weather preference is set in combined_weather_markov.py (default 70%).
WEEK_REPEATS = 2        # Each beach runs 2 x 4 = 8 simulated weeks

#dict to update the fraction of visitors during weather events
#set all to 1 for original version of sim
WEATHER_VISITOR_FRACTIONS = {
    "sunny": 1.0,       # 100% of normal visitors
    "windy": 0.75,      # 75% of normal visitors
    "rainy": 0.25,      # 25% of normal visitors
    "tropical": 0.0     # No visitors during tropical storms
}
# Weather Markov chains are learned and stored ONLY in combined_weather_markov.
# The weekly weather is sampled once per 168-hour week; its matching hourly
# chain selects the current hourly type and subtype each simulated hour.
WEATHER_STATES = combined_weather_markov.WEATHER_TYPES

# Wind-speed and atmospheric-pressure ranges from weather_reference.py.
# Values are the 25th to 75th percentiles of observed HOURLY conditions
# at Virginia Key, NOT arbitrary estimates. Wind km/h, pressure hPa.
# Each hour main draws a value inside the Markov-selected hourly subtype's
# ranges. The tide model receives the resulting weather dictionary.
# Wind direction continues to use the original illustrative random choices;
# the reference table gave only the DOMINANT direction, not its distribution.
# See makeWeatherDetails() below to edit the numeric ranges.
TERRAIN_TYPES = ("water", "wet_sand", "dry_sand", "dirt")
TERRAIN_COLORS = ("#6eb5d6", "#d8b57a", "#f2dba6", "#87a46d")

WEEK_TYPES = ("rainy", "windy", "tropical", "sunny")
OUTPUT_IMAGE = "weather_comparison_final.png"
HEATMAP_IMAGE = "weather_comparison_heatmap_final.png"
DENSITY_IMAGE = "weather_comparison_density_final.png"
DENSITY_WINDOW = 5
MOVEMENT_IMAGE = "weather_comparison_material_movement.png"
ANIMATION_SPEED = 1.5  # 50% faster playback; does not change simulated time.


# -------------------- LOCAL SIMULATION HELPERS --------------------
# Copied from the current main.py so all settings resolve locally.
def checkIntervals():
    """Ensure each event can be scheduled on an exact minute of the hour."""
    intervals = (WEATHER_MINUTES, PEOPLE_MINUTES, LITTER_MINUTES,
                 CLEANER_MINUTES, TRASH_MINUTES)
    if any(not isinstance(x, int) or x <= 0 for x in intervals):
        raise ValueError("Event intervals must be positive integer minutes")
    # The smallest simulation clock tick must divide all frequencies, including
    # those longer than an hour. We advance in those clock ticks, not whole hours.
    from math import gcd
    tick = 60  # Include hour boundaries even if every event runs less often.
    for interval in intervals:
        tick = gcd(tick, interval)
    return tick

def maxWaterLevel(terrain, elevation):
    """Highest water level allowed, in feet.

    MODIFIED: the old cap sat just below the most-inland DIRT row, which still
    let surges drown every sand tile. This cap keeps the KEEP_DRY_SAND_ROWS
    most-inland dry-sand rows above water in every column, so part of the
    beach always stays visible. It is a simulation boundary assumption, not
    an observed limit on Virginia Key water levels.
    """
    if not isinstance(KEEP_DRY_SAND_ROWS, int) or KEEP_DRY_SAND_ROWS < 0:
        raise ValueError("KEEP_DRY_SAND_ROWS must be a whole number, 0 or more")
    inlandLimit = min(elevation[-1]) - 0.001  # Always leave somewhere to stand.
    if KEEP_DRY_SAND_ROWS == 0:
        return inlandLimit
    limits = []
    for c in range(len(terrain[0])):
        dry = sorted(elevation[r][c] for r in range(len(terrain))
                     if terrain[r][c] == "dry_sand")
        # MODIFIED: stop with a clear message instead of silently skipping
        # columns (which could switch the cap off and flood all the sand).
        if len(dry) < KEEP_DRY_SAND_ROWS:
            raise ValueError(
                f"KEEP_DRY_SAND_ROWS = {KEEP_DRY_SAND_ROWS}, but column {c} has "
                f"only {len(dry)} dry-sand row(s) on this {len(terrain)}-row "
                f"grid. Lower KEEP_DRY_SAND_ROWS or use more ROWS.")
        limits.append(dry[-KEEP_DRY_SAND_ROWS])
    return min(min(limits) - 0.001, inlandLimit)

def makeWeatherDetails(weather, severity, rng):
    """Sample hourly wind speed (km/h) and pressure (hPa) for the Markov state.

    The nine intervals below come from weather_reference.py's observed hourly
    25th/75th percentiles. The sampled fields are given directly to
    tideMovement.water_level(details) and to existing beach rules.

    Every simulated hour can draw a new wind speed and pressure, even if the
    Markov chain returns the same weather type/subtype as the previous hour.
    The direction is still sampled from the original illustrative directions.
    """
    if weather == "rainy":
        if severity == "light":
            wind_range = (9.2, 19.1)
            pressure_range = (1014.6, 1018.8)
        elif severity == "medium":
            wind_range = (9.1, 19.7)
            pressure_range = (1014.5, 1018.6)
        elif severity == "heavy":
            wind_range = (8.9, 19.6)
            pressure_range = (1013.5, 1017.8)
        else:
            raise ValueError(f"Unknown rainy subtype: {severity}")

    elif weather == "windy":
        if severity == "light":
            wind_range = (17.6, 18.7)
            pressure_range = (1015.6, 1020.4)
        elif severity == "medium":
            wind_range = (20.0, 21.7)
            pressure_range = (1015.6, 1020.9)
        elif severity == "strong":
            wind_range = (23.8, 28.2)
            pressure_range = (1015.1, 1022.1)
        else:
            raise ValueError(f"Unknown windy subtype: {severity}")

    elif weather == "sunny":
        if severity == "dry":
            wind_range = (8.8, 14.3)
            pressure_range = (1015.9, 1020.0)
        elif severity == "humid":
            wind_range = (5.9, 11.7)
            pressure_range = (1014.5, 1018.3)
        else:
            raise ValueError(f"Unknown sunny subtype: {severity}")

    elif weather == "tropical":
        if severity == "tropical":
            wind_range = (10.5, 34.32)
            pressure_range = (1011.45, 1017.12)
        else:
            raise ValueError(f"Unknown tropical subtype: {severity}")
    else:
        raise ValueError(f"Unknown hourly weather type: {weather}")

    wind_speed = rng.uniform(*wind_range)
    pressure = rng.uniform(*pressure_range)

    return {
        "type": weather,
        "severity": severity,
        "wind_speed": wind_speed,     # km/h for tideMovement
        "pressure": pressure,        # hPa for tideMovement
        "wind_direction": rng.choice(("N", "NE", "E", "S", "SW", "W")),
    }

def createPeopleAndCleaners(terrain, rng):
    """Place people and cleaners only on walkable cells of the actual terrain."""
    People_trash.people.clear()
    People_trash.litter.clear()
    People_trash.addPeople(PEOPLE_COUNT, len(terrain), terrain)
    valid = [(r, c) for r in range(len(terrain)) for c in range(len(terrain[r]))
             if cleaners.isWalkable(r, c, terrain)]
    starting_positions = rng.sample(valid, k=CLEANER_COUNT)
    for r, c in starting_positions:
        cleaners.createCleaner(1, r, c, CLEANER_VISION, terrain)
        cleaners.cleaners[-1]["maxCapacity"] = CLEANER_CAPACITY

    return cleaners.cleaners

    """Convert coordinates generated by People_trash into physical trash items.

    MODIFIED INTEGRATION: People_trash.litter is a pending-event list; main.py
    consumes and clears it so no litter event is counted twice. Material and
    physical properties are initialized by trashInfo.trashInfo().
    """

def updateVisitors(weather, terrain):

    # Determine the percentage of visitors allowed
    # under the current weather conditions.
    fraction = WEATHER_VISITOR_FRACTIONS[weather["type"]]

    # Calculate the target number of visitors.
    targetPeople = round(PEOPLE_COUNT * fraction)

    # Determine the number of people currently on the beach.
    currentPeople = len(People_trash.people)

    # If too many people are present, remove the excess.
    # Removed people are considered to have ended their visit.
    if currentPeople > targetPeople:

        numLeaving = currentPeople - targetPeople

        for i in range(numLeaving):
            People_trash.people.pop()

    # If more visitors are allowed, add new visitors.
    elif currentPeople < targetPeople:

        numEntering = targetPeople - currentPeople

        # Uses the existing function from People_trash.py.
        # New people are placed on walkable terrain.
        People_trash.addPeople(
            numEntering,
            len(terrain),
            terrain
        )

def depositPeopleLitter(terrain, trashGrid, rng):

    People_trash.litter.clear()
    People_trash.litterProb(trashGrid)

    totalWeight = 0.0

    for event in People_trash.litter:

        row, col = People_trash.getPos(event)

        if cleaners.isWalkable(row, col, terrain):

            material = rng.choice(
                (trashInfo.plastic, trashInfo.glass)
            )

            # Create new piece of trash
            newTrash = trashInfo.trashInfo(
                material, trashInfo.free
            )

            # Add trash to the grid
            trashGrid[row][col].append(newTrash)

            # Track weight of created trash
            totalWeight += newTrash["mass"]

    People_trash.litter.clear()

    return totalWeight

def adjacent(row, col, rows, cols):
    """Four cardinal neighbors; no wrapping across beach-grid edges."""
    return [(r, c) for r, c in ((row-1, col), (row+1, col),
                               (row, col-1), (row, col+1))
            if 0 <= r < rows and 0 <= c < cols]

def moveTrash(trashGrid, terrain, weather, rng):
    """Move each physical piece zero or one tile per trash-update interval.

    NEW: the uploaded files have trash properties and a tide model but no
    implemented trash-transport function. This provisional transport model
    factors in terrain, severity, weather type, resistance, density, burial,
    and local flooding. It is NOT an empirical transport law.

    Uses a fresh grid and iterates ORIGINAL pieces once; avoids moving the
    same item repeatedly if it lands in a cell that has not been visited yet.
    """
    rows, cols = len(terrain), len(terrain[0])
    result = [[[] for _ in range(cols)] for _ in range(rows)]
    weather_factor = {"sunny": 0.45, "rainy": 1.45,
                      "windy": 1.75, "tropical": 2.5}[weather["type"]]
    severity_factor = {"dry": 0.7, "humid": 0.9, "light": 0.8,
                       "medium": 1.1, "heavy": 1.5, "strong": 1.6,
                       "tropical": 1.8}[weather["severity"]]
    tile_factor = {"dirt": 0.45, "dry_sand": 0.85,
                   "wet_sand": 0.55, "water": 1.8}
    for row in range(rows):
        for col in range(cols):
            for piece in trashGrid[row][col]:
                here = terrain[row][col]
                resistance = (piece["waterResistance"] if here == "water"
                              or weather["type"] == "rainy"
                              else piece["windResistance"])
                # Dense material moves less often. Coefficients are adjustable.
                density_factor = trashInfo.movementFactor(piece)
                chance = min(1.0, (weather_factor * severity_factor *
                    tile_factor[here] * resistance * density_factor *
                    piece["movementChanceMult"] /
                    piece["movementChanceDenom"] * 4))
                destination = (row, col)
                if rng.random() < chance:
                    choices = adjacent(row, col, rows, cols)
                    if choices:
                        # Surface transport can cross wet sand/water boundaries.
                        # Prefer water during storms/rain; otherwise weakly
                        # favor movement parallel to the shoreline.
                        weights = [(2.2 if terrain[r][c] == "water" and
                                    weather["type"] in ("rainy", "tropical")
                                    else 1.0) for r, c in choices]
                        destination = rng.choices(choices, weights=weights, k=1)[0]
                # Moving dislodges buried litter. Do not rebury it in the
                # same update; exposed pieces can be buried on later updates.
                was_buried = piece["movementChanceMult"] < 1.0
                moved = destination != (row, col)
                target = terrain[destination[0]][destination[1]]
                if was_buried and moved:
                    piece["movementChanceMult"] = 1.0
                elif not was_buried and target in BURIAL_PROBABILITY:
                    if rng.random() < BURIAL_PROBABILITY[target]:
                        piece["movementChanceMult"] = 0.5
                result[destination[0]][destination[1]].append(piece)
    return result

def transferTrashToOcean(trashGrid, oceanGrid, terrain, rng, eligible=None):
    """Transfer exposed 2D water litter into valid ocean surface cells.

    Keep the original ocean geometry; temporarily flooded land without a
    corresponding ocean cell remains in the 2D grid. Preserve object identity.
    eligible restricts entry to pieces present before ocean transport, so newly
    stranded pieces cannot immediately return during the same update.
    """
    transferred = 0.0
    surface = oceanGrid[0]
    for row, line in enumerate(trashGrid):
        for col, cell in enumerate(line):
            if terrain[row][col] != "water" or surface[row][col] is None:
                continue
            remaining = []
            for piece in cell:
                chance = min(1.0, max(0.0, OCEAN_ENTRY_PROBABILITY * piece["buoyancy"]))
                if ((eligible is None or id(piece) in eligible)
                        and piece["movementChanceMult"] >= 1.0
                        and rng.random() < chance):
                    surface[row][col].append(piece)
                    transferred += piece["mass"]
                else:
                    remaining.append(piece)
            cell[:] = remaining
    return transferred

def moveOceanBothWays(oceanGrid, trashGrid, terrain, weather, tideLevel,
                      previousTideLevel, rng):
    """Run existing ocean transport, then admit eligible 2D litter at depth 0."""
    before = countTrash(trashGrid) + oceanMovement.countOceanTrash(oceanGrid)
    eligible = {id(piece) for row in trashGrid for cell in row for piece in cell}
    oceanGrid, stranded = oceanMovement.moveOceanTrash(
        oceanGrid, trashGrid, terrain, weather, tideLevel, previousTideLevel,
        rng, lockedDepth=OCEAN_LOCKED_DEPTH)
    entered = transferTrashToOcean(trashGrid, oceanGrid, terrain, rng, eligible)
    after = countTrash(trashGrid) + oceanMovement.countOceanTrash(oceanGrid)
    if not math.isclose(before, after, rel_tol=1e-9, abs_tol=1e-9):
        raise RuntimeError("Mass conservation failed during two-way ocean transfer")
    return oceanGrid, stranded, entered

def countTrash(trashGrid):
    
    totalWeight = 0.0

    for row in trashGrid:
        for cell in row:
            for trash in cell:
                totalWeight += trash["mass"]

    return totalWeight

def isVisibleCoordinate(row, col):
    """Check whether a coordinate on the padded grid belongs to the display."""
    border = EXTERNAL_BORDER
    return border <= row < border + ROWS and border <= col < border + COLS

def createExternalGrid(visibleTerrain, rng):
    """Generate a hidden border that extends the shape of the original shoreline.

    The hidden trash grid uses padded-grid coordinates. Its central rectangle
    is empty because the visible beach owns those cells and their trash.
    """
    if not isinstance(EXTERNAL_BORDER, int) or EXTERNAL_BORDER < 1:
        raise ValueError("EXTERNAL_BORDER must be a positive integer")
    if not isinstance(EXTERNAL_STARTING_PIECES, int) or EXTERNAL_STARTING_PIECES < 0:
        raise ValueError("EXTERNAL_STARTING_PIECES must be nonnegative")

    border = EXTERNAL_BORDER
    fullRows, fullCols = ROWS + 2 * border, COLS + 2 * border

    # ADDED: Reuse the uploaded grid generator for the outer grid and its trash.
    generatedTerrain, generatedTrash, _zones = initial_beach_grid.createInitialGrid(
        fullRows, fullCols, condition="shoreline", seed=SEED + 1,
        includeOcean=False)
    externalTerrain = [row.copy() for row in generatedTerrain]
    externalTrash = [[cell.copy() for cell in row] for row in generatedTrash]

    # ADDED: Extend the *visible* shoreline bands in all directions.
    # Each hidden column inherits the nearest visible column's curved water
    # edge and sand-band boundaries. This prevents a mismatch at the seam;
    # farther outside the rectangle, the same bands continue naturally.
    boundaries = []
    for col in range(COLS):
        columnTypes = [visibleTerrain[row][col] for row in range(ROWS)]
        firstLand = next((row for row, tile in enumerate(columnTypes)
                          if tile != "water"), ROWS)
        firstDry = next((row for row, tile in enumerate(columnTypes)
                         if tile in ("dry_sand", "dirt")), ROWS)
        firstDirt = next((row for row, tile in enumerate(columnTypes)
                          if tile == "dirt"), ROWS)
        boundaries.append((firstLand, firstDry, firstDirt))

    hiddenCells = []
    for row in range(fullRows):
        for col in range(fullCols):
            if isVisibleCoordinate(row, col):
                # ADDED: Reserve the center for the ORIGINAL visible grid.
                externalTerrain[row][col] = None
                externalTrash[row][col] = []
                continue
            nearCol = min(max(col - border, 0), COLS - 1)
            waterEnd, wetEnd, dryEnd = boundaries[nearCol]
            visibleRow = row - border
            if visibleRow < waterEnd:
                terrain = "water"
            elif visibleRow < wetEnd:
                terrain = "wet_sand"
            elif visibleRow < dryEnd:
                terrain = "dry_sand"
            else:
                terrain = "dirt"
            externalTerrain[row][col] = terrain
            hiddenCells.append((row, col))

    # ADDED: Seed additional external trash using existing material properties.
    for _ in range(EXTERNAL_STARTING_PIECES):
        row, col = rng.choice(hiddenCells)
        material = rng.choice((trashInfo.plastic, trashInfo.glass))
        externalTrash[row][col].append(
            trashInfo.trashInfo(material, trashInfo.free))
    return externalTerrain, externalTrash

def mergeGrids(visibleTerrain, visibleTrash, externalTerrain, externalTrash):
    """Combine both grids for one call to the original moveTrash()."""
    border = EXTERNAL_BORDER
    # ADDED: Copy cell lists but keep the original physical trash dictionaries.
    combinedTerrain = [row.copy() for row in externalTerrain]
    combinedTrash = [[cell.copy() for cell in row] for row in externalTrash]
    for row in range(ROWS):
        for col in range(COLS):
            combinedTerrain[row + border][col + border] = visibleTerrain[row][col]
            combinedTrash[row + border][col + border] = visibleTrash[row][col].copy()
    return combinedTerrain, combinedTrash

def splitGrids(combinedTrash):
    """Return moved trash to separate visible and external cell-list grids."""
    border = EXTERNAL_BORDER
    visibleTrash = [[[] for _ in range(COLS)] for _ in range(ROWS)]
    externalTrash = [[cell.copy() for cell in row] for row in combinedTrash]
    for row in range(ROWS):
        for col in range(COLS):
            rr, cc = row + border, col + border
            visibleTrash[row][col] = combinedTrash[rr][cc].copy()
            externalTrash[rr][cc] = []
    return visibleTrash, externalTrash

def moveTrashAcrossBoundary(visibleTrash, externalTrash, visibleTerrain,
                            externalTerrain, weather, rng):
    """Reuse moveTrash() across both areas and measure mass crossing the seam."""
    # ADDED: Object identity distinguishes individual pieces with equal mass.
    oldVisible = {id(piece): piece["mass"] for row in visibleTrash
                  for cell in row for piece in cell}
    oldExternal = {id(piece): piece["mass"] for row in externalTrash
                   for cell in row for piece in cell}
    combinedTerrain, combinedTrash = mergeGrids(
        visibleTerrain, visibleTrash, externalTerrain, externalTrash)

    # ADDED: Existing weather/terrain-dependent movement is unchanged.
    moved = moveTrash(combinedTrash, combinedTerrain, weather, rng)
    newVisible, newExternal = splitGrids(moved)
    visibleAfter = {id(piece) for row in newVisible for cell in row for piece in cell}
    externalAfter = {id(piece) for row in newExternal for cell in row for piece in cell}
    incoming = sum(mass for identity, mass in oldExternal.items()
                   if identity in visibleAfter)
    outgoing = sum(mass for identity, mass in oldVisible.items()
                   if identity in externalAfter)

    # ADDED: Movement must transfer, rather than duplicate or destroy, trash.
    before = countTrash(visibleTrash) + countTrash(externalTrash)
    after = countTrash(newVisible) + countTrash(newExternal)
    assert math.isclose(before, after, rel_tol=1e-9, abs_tol=1e-9), (
        "Trash mass changed during external/visible movement")
    return newVisible, newExternal, incoming, outgoing

def snapshot(terrain, trashGrid, workers, hour, favored, weather, newLitter):
    """Copy the counts needed for animation, not every physical dictionary."""
    return {"terrain": [[tile for tile in row] for row in terrain],
            "plastic": [[sum(x["material"] == "Plastic" for x in cell)
                         for cell in row] for row in trashGrid],
            "glass": [[sum(x["material"] == "Glass" for x in cell)
                       for cell in row] for row in trashGrid],
            "cleaners": [(w["row"], w["col"]) for w in workers],
            "hour": hour, "favored": favored,
            "weather": weather["type"], "severity": weather["severity"],
            "newLitter": newLitter}

# -------------------- WEATHER COMPARISON --------------------

def comparison_snapshot(terrain, trashGrid, workers, hour, favored, details,
                        created, oceanGrid, externalTrash):
    frame = snapshot(terrain, trashGrid, workers, hour, favored, details, created)
    # Compact arrays keep eight weeks of four beaches manageable in memory.
    frame["terrain"] = np.array([[TERRAIN_TYPES.index(t) for t in row]
                                 for row in terrain], dtype=np.uint8)
    for material in ("plastic", "glass"):
        frame[material] = np.asarray(frame[material], dtype=np.int32)
    frame["ocean_mass"] = oceanMovement.countOceanTrash(oceanGrid)
    frame["hidden_mass"] = countTrash(externalTrash)
    frame["visible_mass"] = countTrash(trashGrid)
    frame["visitors"] = len(People_trash.people)
    frame["removed"] = sum(w["totalCollected"] for w in workers)
    return frame


def findTrashPositions(visibleTrash, externalTrash, oceanGrid):
    """Return {object id: (object, (row, col), depth or None)} for all trash."""
    locations = {}
    for row, line in enumerate(visibleTrash):
        for col, cell in enumerate(line):
            for piece in cell:
                locations[id(piece)] = (piece, (row, col), None)

    # ADDED TRACKING: The hidden ring is padded around the displayed beach.
    for row, line in enumerate(externalTrash):
        for col, cell in enumerate(line):
            for piece in cell:
                locations[id(piece)] = (
                    piece, (row - EXTERNAL_BORDER, col - EXTERNAL_BORDER), None)

    # ADDED TRACKING: The ocean's storage order is [depth][row][col].
    # A None ocean cell is not water and contains no pieces to register.
    for depth, oceanLayer in enumerate(oceanGrid):
        for row, line in enumerate(oceanLayer):
            for col, cell in enumerate(line):
                if cell is not None:
                    for piece in cell:
                        locations[id(piece)] = (piece, (row, col), depth)
    return locations


def tracking_summary(visibleTrash, externalTrash, oceanGrid, previous=None):
    """Hourly endpoint counts and mean 3D Manhattan displacement.

    Previous positions retain object references, preventing ID reuse. Removed
    pieces are excluded; new pieces have a zero baseline until registered.
    """
    current = findTrashPositions(visibleTrash, externalTrash, oceanGrid)
    visible = ocean = 0
    total = 0
    for identity, (piece, (r, c), depth) in current.items():
        if depth is not None:
            ocean += 1
        elif 0 <= r < ROWS and 0 <= c < COLS:
            visible += 1
        if previous is not None and identity in previous:
            _, (old_r, old_c), old_depth = previous[identity]
            total += abs(r-old_r) + abs(c-old_c) + abs((depth or 0)-(old_depth or 0))
    return current, {"visible_count": visible, "ocean_count": ocean,
                     "mean_displacement": total / len(current) if current else float("nan")}


def simulate(weekWeather, hours):
    """Run one independent beach with exactly the original event schedule."""
    tick_minutes = checkIntervals()
    random.seed(SEED)
    rng = random.Random(SEED)
    # The weather module stores its state globally. Reset it for each beach,
    # retaining the already trained conditional transition matrices.
    combined_weather_markov._weekly_current = weekWeather
    combined_weather_markov._hourly_current = None
    combined_weather_markov._generator = np.random.default_rng(SEED)
    current, severity = combined_weather_markov.next_hourly_weather()
    # Clear previous cleaners before each independent comparison beach.
    cleaners.cleaners.clear()
    hourly_counts = Counter({current: 1})
    originalTerrain, trashGrid, _beachZones, oceanGrid = initial_beach_grid.createInitialGrid(
        ROWS, COLS, condition="shoreline", seed=SEED, includeOcean=True,
        depthLevels=OCEAN_DEPTH_LEVELS)
    previousTideLevel = tideMovement.BASE_LEVEL
    oceanIncoming = 0.0
    oceanOutgoing = 0.0
    oceanRng = random.Random(SEED + 2)

    # ADDED: Generate a separately stored hidden perimeter with the same helper.
    externalOriginalTerrain, externalTrash = createExternalGrid(originalTerrain, rng)

    # ADDED: Build the full-area elevation once, using the original tide module.
    # The central rectangle is temporarily filled with visible terrain because
    # the hidden terrain reserves those positions as None.
    combinedOriginal, _combinedTrash = mergeGrids(
        originalTerrain, trashGrid, externalOriginalTerrain, externalTrash)
    externalElevation = tideMovement.create_elevation_grid(combinedOriginal)
    externalTerrain = externalOriginalTerrain
    elevation = tideMovement.create_elevation_grid(originalTerrain)
    tideCap = maxWaterLevel(originalTerrain, elevation)
    workers = createPeopleAndCleaners(originalTerrain, rng)
    details = makeWeatherDetails(current, severity, rng)
    terrain = originalTerrain
    created = 0
    frames = [comparison_snapshot(terrain, trashGrid, workers, 0, weekWeather,
                                  details, 0, oceanGrid, externalTrash)]
    # Track transport-only net changes in visible tile occupancy by material.
    movement = {material: 0 for material in ("plastic", "glass")}
    frames[0]["material_movement"] = movement.copy()
    previous_positions, summary = tracking_summary(trashGrid, externalTrash, oceanGrid)
    frames[0].update(summary)
    frames[0]["tide_level"] = None  # No applied hourly tide at initialization.
    frames[0]["wind_speed"] = None

    def material_counts():
        frame = snapshot(terrain, trashGrid, workers, 0, weekWeather, details, created)
        return {material: np.array(frame[material], dtype=np.int64, copy=True)
                for material in movement}

    def record_transport(before):
        after = material_counts()
        for material in movement:
            delta = after[material] - before[material]
            gains = np.maximum(delta, 0).sum()
            losses = np.maximum(-delta, 0).sum()
            # A move within the beach produces a gain and loss; count once.
            # Boundary entries/exits also contribute. Opposing moves may cancel.
            movement[material] += int(max(gains, losses))

    # MODIFIED: Initial mass includes visible trash and the external reservoir.
    startingTrash = (countTrash(trashGrid) + countTrash(externalTrash)
                     + oceanMovement.countOceanTrash(oceanGrid))
    # ADDED: Cumulative boundary movement counts repeated crossings if they occur.
    incomingTotal = 0.0
    outgoingTotal = 0.0

    for minute in range(0, hours * 60, tick_minutes):
        favored = weekWeather

        if minute % WEATHER_MINUTES == 0:
            # Hour zero was selected before the loop; advance on later hours.
            if minute > 0:
                current, severity = combined_weather_markov.next_hourly_weather()
                hourly_counts[current] += 1
                details = makeWeatherDetails(current, severity, rng)
            # Pass this hour's sampled wind speed, direction and pressure to tide.
            tideLevel = tideMovement.water_level(details)
            # MODEL LIMITATION: extreme illustrative surges can submerge the
            # entire finite grid, leaving nowhere for people to stand. Cap
            # inundation just below the most-inland row's minimum elevation,
            # preserving a narrow emergency dry strip instead of crashing.
            # This is a boundary assumption, not an observed tide constraint.
            tideLevel = min(tideLevel, tideCap)
            terrain = tideMovement.update_tides_grid(
                originalTerrain, elevation, tideLevel)

            # ADDED: Apply the identical water level to the hidden perimeter.
            floodedExternal = tideMovement.update_tides_grid(
                combinedOriginal, externalElevation, tideLevel)
            externalTerrain = [row.copy() for row in floodedExternal]
            # ADDED: Keep the visible center excluded from the hidden terrain.
            for row in range(ROWS):
                for col in range(COLS):
                    externalTerrain[row + EXTERNAL_BORDER][col + EXTERNAL_BORDER] = None
                
            # MODIFIED:
            # Update beach attendance based on the current weather.
            # Tropical storms remove all visitors, while rainy weather
            # reduces the number of people on the beach.
            updateVisitors(details, terrain)
            # Weather-inundated people and cleaners are repositioned onto
            # walkable tiles to keep all subsequent moves physically valid.
            safe = [(r, c) for r, line in enumerate(terrain)
                    for c in range(len(line)) if cleaners.isWalkable(r, c, terrain)]
            if not safe:
                raise RuntimeError("Weather flooded every walkable tile")
            for person in People_trash.people:
                if not People_trash.isWalkable(person["row"], person["col"], terrain):
                    person["row"], person["col"] = rng.choice(safe)
                    person["previousPosition"] = None
            for worker in workers:
                if not cleaners.isWalkable(worker["row"], worker["col"], terrain):
                    worker["row"], worker["col"] = rng.choice(safe)
                    worker["previousPosition"] = None
                if not cleaners.isWalkable(worker["startRow"], worker["startCol"], terrain):
                    worker["startRow"], worker["startCol"] = worker["row"], worker["col"]

        if minute % PEOPLE_MINUTES == 0:
            for person in People_trash.people:
                People_trash.moveRandomly(person, terrain)
        if minute % LITTER_MINUTES == 0:
            created += depositPeopleLitter(terrain, trashGrid, rng)
            # Register new litter before transport, so its first displacement
            # is measured from its deposition location, not its first endpoint.
            for identity, location in findTrashPositions(trashGrid, externalTrash, oceanGrid).items():
                previous_positions.setdefault(identity, location)
        if minute % TRASH_MINUTES == 0:
            # MODIFIED: Move both grids together using the ORIGINAL moveTrash().
            # One movement update can carry objects onto or off the visible beach.
            before = material_counts()
            trashGrid, externalTrash, movedIn, movedOut = moveTrashAcrossBoundary(
                trashGrid, externalTrash, terrain, externalTerrain, details, rng)
            incomingTotal += movedIn
            outgoingTotal += movedOut
            record_transport(before)
        # Ocean transport uses the same hourly weather and capped tide level.
        # Run after 2D transport so newly stranded pieces do not move twice.
        if minute % WEATHER_MINUTES == 0:
            before = material_counts()
            oceanGrid, stranded, entered = moveOceanBothWays(
                oceanGrid, trashGrid, terrain, details, tideLevel,
                previousTideLevel, oceanRng)
            oceanOutgoing += entered
            previousTideLevel = tideLevel
            oceanIncoming += stranded
            record_transport(before)
        if (minute >= CLEANER_INTERVAL
                and minute % CLEANER_INTERVAL < CLEANER_DURATION
                and minute % CLEANER_MINUTES == 0):
        
            for worker in workers:
                cleaners.cleanerMovement(worker, terrain, trashGrid)
        if (minute + tick_minutes) % 60 == 0:
            hour = (minute + tick_minutes) // 60
            # Record every hour for the heat-map slider.
            frames.append(comparison_snapshot(terrain, trashGrid, workers,
                hour, favored, details, created, oceanGrid, externalTrash))
            frames[-1]["material_movement"] = movement.copy()
            previous_positions, summary = tracking_summary(
                trashGrid, externalTrash, oceanGrid, previous_positions)
            frames[-1].update(summary)
            frames[-1]["tide_level"] = tideLevel
            frames[-1]["wind_speed"] = details["wind_speed"]
    removed = sum(w["totalCollected"] for w in workers)
    remaining = countTrash(trashGrid) + countTrash(externalTrash) + oceanMovement.countOceanTrash(oceanGrid)
    if not math.isclose(remaining + removed, startingTrash + created, rel_tol=1e-9, abs_tol=1e-9):
        raise RuntimeError(f"Mass conservation failed for {weekWeather}")
    print(f"{weekWeather.title()}: initial {startingTrash:.3f} kg | added {created:.3f} kg | "
          f"collected {removed:.3f} kg | remaining {remaining:.3f} kg | "
          f"ocean-to-beach {oceanIncoming:.3f} kg | beach-to-ocean {oceanOutgoing:.3f} kg | "
          f"hourly weather counts: {dict(hourly_counts)}", flush=True)
    return frames


def visualize_comparison(results, animate=True):
    fig, axes = plt.subplots(2, 2, figsize=(13, 10))
    fig.subplots_adjust(top=.90, bottom=.10, hspace=.35, wspace=.12)
    cmap = ListedColormap(TERRAIN_COLORS)
    legend = [Patch(color=color, label=tile.replace("_", " ").title())
              for tile, color in zip(TERRAIN_TYPES, TERRAIN_COLORS)]
    legend += [Line2D([], [], marker="o", linestyle="None", color="#bf3126", label="Plastic"),
               Line2D([], [], marker="s", linestyle="None", color="#542f98", label="Glass"),
               Line2D([], [], marker="x", linestyle="None", color="black", label="Cleaner")]
    fig.legend(handles=legend, loc="lower center", ncol=7, fontsize=9)
    artists = []
    for ax, week in zip(axes.flat, WEEK_TYPES):
        frame = results[week][0]
        image = ax.imshow(frame["terrain"], cmap=cmap, vmin=0, vmax=3, interpolation="nearest")
        plastic = ax.scatter([], [], marker="o", c="#bf3126", edgecolors="white", linewidths=.4)
        glass = ax.scatter([], [], marker="s", c="#542f98", edgecolors="white", linewidths=.4)
        workers = ax.scatter([], [], marker="x", c="black", s=65)
        ax.set(xlim=(-.5, COLS-.5), ylim=(ROWS-.5, -.5), xlabel="Beach column", ylabel="Beach row")
        artists.append((ax, week, image, plastic, glass, workers))
    def draw(index):
        hour = results[WEEK_TYPES[0]][index]["hour"]
        fig.suptitle(f"Fixed weekly weather comparison | Hour {hour} / {results[WEEK_TYPES[0]][-1]['hour']}", fontsize=15)
        for ax, week, image, plastic, glass, workers in artists:
            frame = results[week][index]
            image.set_data(frame["terrain"])
            for key, scatter in (("plastic", plastic), ("glass", glass)):
                grid = frame[key]
                rr, cc = np.nonzero(grid)
                scatter.set_offsets(np.column_stack((cc, rr)))
                scatter.set_sizes(25 + 16 * np.minimum(grid[rr, cc], 8))
            workers.set_offsets(np.asarray([(c, r) for r, c in frame["cleaners"]]).reshape(-1, 2))
            pieces = int(frame["plastic"].sum() + frame["glass"].sum())
            ax.set_title(f"{week.title()} weeks | Hourly: {frame['weather']} ({frame['severity']})\n"
                         f"Beach: {pieces} pieces / {frame['visible_mass']:.2f} kg | Visitors: {frame['visitors']}\n"
                         f"Ocean: {frame['ocean_mass']:.2f} kg | Hidden: {frame['hidden_mass']:.2f} kg", fontsize=10)
        return []
    n = len(results[WEEK_TYPES[0]])
    draw(n-1)
    fig.savefig(OUTPUT_IMAGE, dpi=150)
    if animate:
        draw(0)
        animation = FuncAnimation(fig, draw, frames=list(range(0, n-1, DISPLAY_EVERY_HOURS)) + [n-1], interval=max(1, round(ANIMATION_INTERVAL_MS / ANIMATION_SPEED)), repeat=False)
        plt.show()
        return animation
    plt.close(fig)
    return None


def regional_density(counts, window=DENSITY_WINDOW):
    """Count pieces in a centered neighborhood; outside visible grid is excluded."""
    if window < 1 or window % 2 == 0:
        raise ValueError("Density window must be a positive odd integer")
    radius = window // 2
    padded = np.pad(counts, ((radius, radius), (radius, radius)), mode="constant")
    # Integral image gives the neighborhood sum without SciPy.
    integral = np.pad(padded, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    return (integral[window:, window:] - integral[:-window, window:]
            - integral[window:, :-window] + integral[:-window, :-window])


def visualize_heatmaps(results, interactive=True):
    """Switch between exact counts and regional counts at any recorded hour."""
    hours = np.array([frame["hour"] for frame in results[WEEK_TYPES[0]]])
    exact = {week: [f["plastic"] + f["glass"] for f in results[week]]
             for week in WEEK_TYPES}
    regional = {week: [regional_density(grid).astype(np.int32)
                       for grid in exact[week]] for week in WEEK_TYPES}
    datasets = {"Exact locations": exact, "Regional density": regional}
    peaks = {mode: max(1, max(int(grid.max()) for grids in data.values()
                             for grid in grids)) for mode, data in datasets.items()}
    labels = {"Exact locations": "Trash pieces per tile (plastic + glass)",
              "Regional density": f"Trash pieces in {DENSITY_WINDOW} x {DENSITY_WINDOW} neighborhood"}
    fig, axes = plt.subplots(2, 2, figsize=(13, 9))
    fig.subplots_adjust(left=.08, right=.85, bottom=.22, top=.88,
                        hspace=.36, wspace=.25)
    images = []
    for ax, week in zip(axes.flat, WEEK_TYPES):
        image = ax.imshow(exact[week][-1], cmap="hot_r", vmin=0,
                          vmax=peaks["Exact locations"], interpolation="nearest")
        ax.set(xlabel="Beach column", ylabel="Beach row")
        images.append(image)
    cax = fig.add_axes([.89, .27, .023, .55])
    colorbar = fig.colorbar(images[0], cax=cax)
    slider_ax = fig.add_axes([.17, .13, .65, .035])
    slider = Slider(slider_ax, "Hour", int(hours[0]), int(hours[-1]),
                    valinit=int(hours[-1]), valstep=hours, valfmt="%0.0f")
    mode_ax = fig.add_axes([.17, .025, .29, .085])
    modes = RadioButtons(mode_ax, tuple(datasets), active=1)
    fig.text(.49, .065, "Regional view counts nearby pieces, not just the center tile.\n"
             "Outside the visible grid is excluded. Shared scale within each mode.", fontsize=9)

    def update(_=None):
        index = int(np.argmin(np.abs(hours - slider.val)))
        hour = int(hours[index])
        mode = modes.value_selected
        fig.suptitle(f"{mode} | Hour {hour} / {hours[-1]}  "
                     f"(Day {hour / 24:.2f})", fontsize=15)
        for ax, week, image in zip(axes.flat, WEEK_TYPES, images):
            frame = results[week][index]
            image.set_data(datasets[mode][week][index])
            image.set_clim(0, peaks[mode])
            ax.set_title(f"{week.title()} weeks | {exact[week][index].sum()} pieces\n"
                         f"Hourly: {frame['weather']} ({frame['severity']})")
        colorbar.update_normal(images[0])
        colorbar.set_label(labels[mode])
        fig.canvas.draw_idle()

    slider.on_changed(update)
    modes.on_clicked(update)
    modes.set_active(0)
    fig.savefig(HEATMAP_IMAGE, dpi=150)
    modes.set_active(1)
    fig.savefig(DENSITY_IMAGE, dpi=150)
    if interactive:
        plt.show()
    else:
        plt.close(fig)
    return fig, slider, modes


def visualize_material_movement(results, interactive=True):
    """Compare cumulative transport-only net tile changes, not distance traveled."""
    fig, axes = plt.subplots(2, 2, figsize=(13, 9), sharex=True, sharey=True)
    for ax, week in zip(axes.flat, WEEK_TYPES):
        frames = results[week]
        hours = [frame["hour"] for frame in frames]
        for material, color in (("plastic", "#bf3126"), ("glass", "#542f98")):
            values = [frame["material_movement"][material] for frame in frames]
            ax.plot(hours, values, color=color, linewidth=2, label=material.title())
        ax.set(title=week.title() + " weeks", xlabel="Simulated hour",
               ylabel="Cumulative net piece movements (minimum)")
        ax.grid(alpha=.25)
        ax.set_ylim(bottom=0)
        ax.legend()
    fig.suptitle("Plastic vs. glass transport by weekly weather", fontsize=16)
    fig.text(.5, .025, "Visible beach only: net tile changes during wind/tide transport and two-way ocean exchange.\n"
             "Litter creation and cleaning excluded. Opposing moves can cancel; not individual travel distance.",
             ha="center", fontsize=10)
    fig.tight_layout(rect=(0, .08, 1, .95))
    fig.savefig(MOVEMENT_IMAGE, dpi=150)
    if interactive:
        plt.show()
    else:
        plt.close(fig)
    return fig


def visualize_tracking_summary(results, interactive=True):
    """Six main.py tracking panels, with one weekly scenario visible at a time."""
    from matplotlib.collections import PolyCollection
    colors = {"sunny": "#e8b74a", "windy": "#4d92bd",
              "rainy": "#62976b", "tropical": "#b76a9d"}
    fig, axs = plt.subplots(6, 1, figsize=(13, 11), sharex=True,
                            gridspec_kw={"height_ratios": [1, 1, 1, .55, 1, 1]})
    fig.subplots_adjust(left=.10, right=.79, top=.91, bottom=.07, hspace=.65)
    selector_ax = fig.add_axes([.82, .72, .16, .17])
    selector_ax.set_title("Weekly weather", fontsize=10)
    selector = RadioButtons(selector_ax, [w.title() for w in WEEK_TYPES])
    specs = [(0, "visible_count", "Total Trash on Visible Beach", "Pieces"),
             (1, "ocean_count", "Total Trash in Ocean", "Pieces"),
             (2, "mean_displacement", "Mean Trash Displacement per Hour", "Grid units"),
             (4, "tide_level", "Applied Water Level", "Feet"),
             (5, "wind_speed", "Hourly Wind Speed", "km/h")]
    lines = {}
    for i, key, title, ylabel in specs:
        ax = axs[i]
        lines[key], = ax.plot([], [], linewidth=1.2)
        ax.set(title=title, ylabel=ylabel)
        ax.grid(alpha=.25)
        # Common y scales across scenarios make toggling a fair comparison.
        values = [f[key] for frames in results.values() for f in frames
                  if f[key] is not None and math.isfinite(f[key])]
        if values:
            lo, hi = min(values), max(values)
            pad = max((hi-lo)*.05, abs(hi)*.01, .01)
            ax.set_ylim(min(0, lo-pad) if lo < 0 else max(0, lo-pad), hi+pad)
    weather_ax = axs[3]
    weather_ax.set(title="Hourly Weather Type", ylabel="Weather", ylim=(0,1), yticks=[])
    strip = PolyCollection([], edgecolors="none")
    weather_ax.add_collection(strip)
    fig.legend(handles=[Patch(color=c, label=w.title()) for w,c in colors.items()],
               loc="center left", bbox_to_anchor=(.81,.56), frameon=False,
               title="Hourly weather")
    axs[-1].set_xlabel("Simulation timestep (hours)")
    fig.text(.82,.36,"Select a week type\nto update all six panels.\n\nShared scales across\nweather scenarios.", fontsize=9, va="top")
    fig.text(.1,.018,"Displacement: hourly endpoint Manhattan distance, including depth changes; collected pieces excluded.", fontsize=8)

    def update(label):
        week = label.lower()
        frames = results[week]
        hours = [f["hour"] for f in frames]
        for _, key, _, _ in specs:
            lines[key].set_data(hours, [float("nan") if f[key] is None else f[key] for f in frames])
        # Hour h describes the weather applied during (h-1, h].
        strip.set_verts([[(h-1,0),(h,0),(h,1),(h-1,1)] for h in hours[1:]])
        strip.set_facecolors([colors[f["weather"]] for f in frames[1:]])
        axs[-1].set_xlim(0, max(1, hours[-1]))
        fig.suptitle(f"Beach and Ocean Simulation Over Time | {week.title()} weeks", fontsize=15)
        fig.canvas.draw_idle()

    selector.on_clicked(update)
    # Save all four scenarios for offline use, but open only a single window.
    for index, week in enumerate(WEEK_TYPES):
        selector.set_active(index)
        fig.savefig(f"weather_comparison_tracking_{week}.png", dpi=150)
    selector.set_active(0)
    if interactive:
        plt.show()
    else:
        plt.close(fig)
    return fig, selector

def kruskalWeatherComparison(results):

    # Store the final trash distribution for each weather type.
    distributions = {}

    # Loop through the four favored weekly weather types.
    for weather in WEEK_TYPES:

        # Obtain the final recorded frame.
        finalFrame = results[weather][-1]

        # Combine plastic and glass counts for each grid cell.
        totalTrash = (
            finalFrame["plastic"] + finalFrame["glass"]
        )

        # Convert the 2D grid into a 1D array of trash counts.
        distributions[weather] = totalTrash.flatten()

    # Perform the Kruskal-Wallis H-test.
    statistic, pValue = kruskal(
        distributions["rainy"],
        distributions["windy"],
        distributions["tropical"],
        distributions["sunny"]
    )

    # Print the test results.
    print("\nKruskal-Wallis Weather Comparison")
    print("H statistic:", statistic)
    print("P-value:", pValue)

    # Determine whether the result is statistically significant.
    if pValue < 0.05:
        print("Reject the null hypothesis.")
        print("At least one trash count distribution differs significantly.")
    else:
        print("Fail to reject the null hypothesis.")

    # Print descriptive statistics for each weather regime.
    for weather in WEEK_TYPES:

        print("\nWeather:", weather)
        print("Sample size:", len(distributions[weather]))
        print("Mean:", np.mean(distributions[weather]))
        print("Median:", np.median(distributions[weather]))
        print("Standard deviation:", np.std(distributions[weather]))
        print("Total trash:", np.sum(distributions[weather]))

    return statistic, pValue
def run_comparison(hours=None, use_historical=None, animate=None):
    max_hours = WEEK_REPEATS * len(WEATHER_STATES) * HOURS_PER_WEEK
    if hours is None:
        hours = MAX_HOURS if MAX_HOURS is not None else max_hours
    if use_historical is None:
        use_historical = USE_HISTORICAL_WEATHER
    if animate is None:
        animate = SHOW_ANIMATION
    combined_weather_markov.initialize_weather(seed=SEED, use_historical=use_historical)
    print(f"Comparing {hours} hours per beach | {combined_weather_markov.get_weather_summary()['source']}", flush=True)
    results = {}
    for week in WEEK_TYPES:
        print(f"Running {week} weeks...", flush=True)
        results[week] = simulate(week, hours)
    visualize_comparison(results, animate)
    visualize_heatmaps(results, interactive=animate)
    visualize_material_movement(results, interactive=animate)
    visualize_tracking_summary(results, interactive=animate)
    # Compare the final trash distributions statistically.
    kruskalWeatherComparison(results)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hours", type=int, help="Shorter test duration")
    parser.add_argument("--offline", action="store_true", help="Use illustrative weather probabilities, not historical training")
    parser.add_argument("--no-animation", action="store_true", help="Save final comparison, heat-map, movement and tracking images without interactive windows")
    args = parser.parse_args()
    run_comparison(args.hours, False if args.offline else None,
                   False if args.no_animation else None)
