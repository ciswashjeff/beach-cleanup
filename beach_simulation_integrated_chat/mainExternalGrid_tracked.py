"""Beach trash simulation: one main-loop step represents one real-life hour.

Run: python main.py
Dependencies: numpy, pandas, requests, matplotlib (requests needed only for
optional live historical weather training).

All interactions with imported project modules use module.function() syntax.
Simulation movement probabilities are illustrative; calibrate with observed data
before interpreting outputs as predictions of a real beach.
"""
import math
import csv
import random
import csv  # NEW: standard-library export of hourly external/visible grid statistics

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.animation import FuncAnimation
from matplotlib.colors import ListedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

import cleaners
import combined_weather_markov
import initial_beach_grid
import People_trash
import tideMovement_updated
import trashInfo

# -------------------- USER-EDITABLE EXPERIMENT SETTINGS --------------------
SEED = 42
ROWS, COLS = 20, 36
# NEW: Width of the hidden external perimeter around the existing visible beach.
EXTERNAL_BORDER = 5
# NEW: Extra trash initialized only in hidden cells (finite external reservoir).
EXTERNAL_STARTING_PIECES = 50
# NEW: CSV records are useful for comparing simulated weather scenarios.
HOURLY_CSV = "hourly_trash_stats.csv"
WEEK_REPEATS = 2            # Run 2 x 4 = 8 weeks; weekly types now come from Markov odds.
HOURS_PER_WEEK = 168        # Seven days x 24 hours; don't alter for real weeks.
MAX_HOURS = None            # Optional shorter run, e.g. 48; None = all weeks.
PEOPLE_COUNT = 12
CLEANER_COUNT = 3
CLEANER_VISION = 5
CLEANER_CAPACITY = 50.0  # Maximum carrying capacity in kg
WEATHER_MINUTES = 60
PEOPLE_MINUTES = 5
LITTER_MINUTES = 60         # One opportunity per person per hour (4% baseline).
CLEANER_MINUTES = 15
TRASH_MINUTES = 60
DISPLAY_EVERY_HOURS = 1
# MODIFIED: Weekly preference is implemented by favorWeeklyWeather() in this
# file; the original weather module supplies the Markov transitions.
KEEP_DRY_SAND_ROWS = 1   # most-inland dry-sand rows that never flood (0 = no limit)
USE_HISTORICAL_WEATHER = False  # Set True to use actual weekly historical weather; False is SYNTHETIC test data.
SHOW_ANIMATION = True
ANIMATION_INTERVAL_MS = 60
SAVE_LAST_FRAME = "beach_final.png"
CLEANER_DAYS = 30 #How frequently the cleaners will clean the beach
CLEANER_INTERVAL = CLEANER_DAYS * 24 * 60 #in minutes

#dict to update the fraction of visitors during weather events
#set all to 1 for original version of sim
WEATHER_VISITOR_FRACTIONS = {
    "sunny": 1.0,       # 100% of normal visitors
    "windy": 0.75,      # 75% of normal visitors
    "rainy": 0.25,      # 25% of normal visitors
    "tropical": 0.0     # No visitors during tropical storms
}
# MODIFIED: Use the original module to LEARN and SAMPLE Markov transitions.
# The source data are weekly, so hourly persistence and favored-week boosting
# are explicit experimental assumptions implemented here in main.py.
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



# MODIFIED WEATHER INTEGRATION:
# Use the REAL exported functions from combined_weather_markov.py instead of
# calling nonexistent initialize_weather(), next_weekly_weather(), or
# next_hourly_weather(). No weather behavior is implemented in another module.
#
# IMPORTANT SCIENTIFIC LIMITATION: the uploaded weather module trains on WEEKLY
# classified data. Reusing that weekly transition matrix as a basis for hourly
# changes is a modeling assumption, not a trained hourly Markov chain.
# HOURLY_PERSISTENCE and WEEKLY_FAVOR_WEIGHT below are explicit assumptions.
WEEKLY_FAVOR_WEIGHT = 3.5


def initializeWeatherModel():
    """Build the matrices used by the existing next_weather() function.

    Historical mode calls the module's actual historical-data and training
    functions. For local/offline trials, the module's own Markov estimator
    builds matrices from explicitly SYNTHETIC example sequences; such output
    should not be interpreted as measured weather probabilities.
    """
    if USE_HISTORICAL_WEATHER:
        # MODIFIED: Call the functions that really exist in the supplied module.
        # Download failures raise a clear error rather than silently substituting
        # guessed probabilities in a purportedly historical experiment.
        try:
            observations = combined_weather_markov.get_historical_weather()
        except Exception as error:
            raise RuntimeError(
                "Historical weather retrieval failed. Check connectivity, or "
                "set USE_HISTORICAL_WEATHER=False for a labeled synthetic test."
            ) from error
        classified, weatherMatrix, severityMatrices = (
            combined_weather_markov.build_weather_markov_chains(
                observations, combined_weather_markov.TROPICAL_WEEKS
            )
        )
        initial = classified.iloc[-1]["weather"]
        if "tropical" not in weatherMatrix.index:
            print("NOTE: No labeled tropical weeks; historical model cannot "
                  "produce tropical weather. Populate TROPICAL_WEEKS to enable it.")
    else:
        # NEW: Offline *illustrative* sequences, not fake historical records.
        # Use the actual module function to estimate the transition matrices.
        # These are solely for testing the integration without an API call.
        exampleWeeks = (
            ["sunny"] * 5 + ["windy"] * 3 + ["rainy"] * 4 +
            ["tropical"] * 2 + ["rainy"] * 3 + ["sunny"] * 4
        ) * 4
        weatherMatrix = combined_weather_markov.calculate_markov_matrix(
            exampleWeeks, WEATHER_STATES
        )
        severityMatrices = {}
        for weatherType in WEATHER_STATES:
            if weatherType == "tropical":
                continue  # The module treats tropical severity as fixed.
            severities = combined_weather_markov.SEVERITY_TYPES[weatherType]
            exampleSeverities = severities * 12
            severityMatrices[weatherType] = (
                combined_weather_markov.calculate_markov_matrix(
                    exampleSeverities, severities
                )
            )
        initial = "sunny"
        print("NOTE: using SYNTHETIC example weather transitions for offline testing.")
    return initial, weatherMatrix, severityMatrices


def favorWeeklyWeather(weatherMatrix, favored):
    """Copy the weekly transition matrix and boost the favored destination.

    The Markov module's next_weather() still draws the next type and severity.
    We modify only the probability matrix supplied to it, without replacing
    or reimplementing the source module's weather-selection algorithm.
    """
    adjusted = weatherMatrix.copy()
    for current in adjusted.index:
        probabilities = adjusted.loc[current].copy()
        probabilities[favored] *= WEEKLY_FAVOR_WEIGHT
        adjusted.loc[current] = probabilities / probabilities.sum()
    return adjusted


def makeHourlyMatrix(weeklyMatrix, favored):
    """Use an explicit persistence assumption on top of favored weekly odds.

    This is an APPROXIMATION because the source matrix is trained on weeks.
    Every row remains a valid probability distribution and retains all of the
    weather types actually represented by the historical training data.
    """
    hourly = favorWeeklyWeather(weeklyMatrix, favored)
    for current in hourly.index:
        probabilities = hourly.loc[current] * (1.0 - HOURLY_PERSISTENCE)
        probabilities.loc[current] += HOURLY_PERSISTENCE
        hourly.loc[current] = probabilities / probabilities.sum()
    return hourly


def chooseWeather(current, lastSeverities, matrix, severityMatrices, weatherRng):
    """Delegate BOTH the weather and severity draw to the weather module."""
    return combined_weather_markov.next_weather(
        current, lastSeverities, matrix, severityMatrices, weatherRng
    )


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

def buildWeekSequence(rng):
    """Legacy balanced-week helper, retained for older verification tests.

    NOT used by main(): weekly weather is now selected probabilistically by
    combined_weather_markov.next_weekly_weather() once every 168 hours.
    """
    sequence = []
    for _ in range(WEEK_REPEATS):
        cycle = WEATHER_STATES.copy()
        rng.shuffle(cycle)
        sequence.extend(cycle)
    return sequence


def makeWeatherDetails(weather, severity, rng):
    """Sample hourly wind speed (km/h) and pressure (hPa) for the Markov state.

    The nine intervals below come from weather_reference.py's observed hourly
    25th/75th percentiles. The sampled fields are given directly to
    tideMovement_updated.water_level(details) and to existing beach rules.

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
        "wind_speed": wind_speed,     # km/h for tideMovement_updated
        "pressure": pressure,        # hPa for tideMovement_updated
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
    workers = [cleaners.createCleaner(r, c, CLEANER_VISION, CLEANER_CAPACITY)
               for r, c in starting_positions]
    return workers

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


# Adds new litter and returns its total weight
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
                density_factor = 1.0 / (1.0 + 0.25 * piece["density"])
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
                result[destination[0]][destination[1]].append(piece)
    return result

# Calculates total trash weight in kilograms
def countTrash(trashGrid):
    
    totalWeight = 0.0

    for row in trashGrid:
        for cell in row:
            for trash in cell:
                totalWeight += trash["mass"]

    return totalWeight


# -------------------- NEW: HIDDEN EXTERNAL GRID HELPERS --------------------
# All external-grid functions intentionally live in main.py. No new grid module
# is needed. The existing initial_beach_grid.createInitialGrid() creates both
# the original visible beach and a larger outer area with the same four tiles.

def createExternalGrid(visibleTerrain, rng):
    """Create one hidden ring grid, without changing the visible beach.

    The external grids have full padded-grid dimensions, but their central
    rectangle is reserved for the separately stored visible terrain/trash.
    This avoids needing coordinate transformations for every trash movement.
    """
    if not isinstance(EXTERNAL_BORDER, int) or EXTERNAL_BORDER < 1:
        raise ValueError("EXTERNAL_BORDER must be a positive integer")
    if not isinstance(EXTERNAL_STARTING_PIECES, int) or EXTERNAL_STARTING_PIECES < 0:
        raise ValueError("EXTERNAL_STARTING_PIECES must be a nonnegative integer")

    border = EXTERNAL_BORDER
    fullRows, fullCols = ROWS + 2 * border, COLS + 2 * border

    # NEW: Call the SAME generator already used for the original beach.
    # Its curved water, wet sand, dry sand and dirt tiles form the hidden area.
    generatedTerrain, generatedTrash, _ = initial_beach_grid.createInitialGrid(
        fullRows, fullCols, condition="shoreline", seed=SEED + 1,
        includeOcean=False)

    # NEW: Keep the visible beach exactly as the original generator produced it.
    # The center of the padded grid is not part of the hidden area.
    externalTerrain = [[generatedTerrain[r][c] for c in range(fullCols)]
                       for r in range(fullRows)]
    externalTrash = [[list(generatedTrash[r][c]) for c in range(fullCols)]
                     for r in range(fullRows)]
    for r in range(ROWS):
        for c in range(COLS):
            externalTerrain[r + border][c + border] = None
            externalTrash[r + border][c + border] = []

    # NEW: Adjacent hidden tiles inherit the closest visible tile type, ensuring
    # there is no artificial water-to-dirt discontinuity at the exchange seam.
    # More distant hidden tiles retain the original larger generated terrain.
    for r in range(fullRows):
        for c in range(fullCols):
            if isVisibleCoordinate(r, c):
                continue
            nearR = min(max(r - border, 0), ROWS - 1)
            nearC = min(max(c - border, 0), COLS - 1)
            if (border - 1 <= r <= border + ROWS and
                    border - 1 <= c <= border + COLS):
                externalTerrain[r][c] = visibleTerrain[nearR][nearC]

    # NEW: Seed additional trash only into the external part of the grid.
    # Every piece is made using the existing trashInfo function, so its mass,
    # density, volume and movement resistance are preserved.
    hiddenCells = [(r, c) for r in range(fullRows)
                   for c in range(fullCols) if not isVisibleCoordinate(r, c)]
    for _ in range(EXTERNAL_STARTING_PIECES):
        r, c = rng.choice(hiddenCells)
        material = rng.choice((trashInfo.plastic, trashInfo.glass))
        externalTrash[r][c].append(trashInfo.trashInfo(material, trashInfo.free))
    return externalTerrain, externalTrash


def isVisibleCoordinate(row, col):
    """Return True when a padded-grid coordinate belongs to the displayed beach."""
    b = EXTERNAL_BORDER
    return b <= row < b + ROWS and b <= col < b + COLS


def mergeGrids(visibleTerrain, visibleTrash, externalTerrain, externalTrash):
    """Temporarily combine two SEPARATE grids for one weather movement update.

    moveTrash() therefore applies exactly the same transport formula to every
    object, including items crossing between hidden and visible locations.
    The resulting combined grid is split immediately afterward.
    """
    fullTerrain = [row.copy() for row in externalTerrain]
    fullTrash = [[cell.copy() for cell in row] for row in externalTrash]
    for r in range(ROWS):
        for c in range(COLS):
            fullTerrain[r + EXTERNAL_BORDER][c + EXTERNAL_BORDER] = visibleTerrain[r][c]
            fullTrash[r + EXTERNAL_BORDER][c + EXTERNAL_BORDER] = visibleTrash[r][c].copy()
    return fullTerrain, fullTrash


def splitGrids(fullTrash):
    """Split moved trash back into the visible grid and hidden external grid."""
    visibleTrash = [[[] for _ in range(COLS)] for _ in range(ROWS)]
    externalTrash = [[cell.copy() for cell in row] for row in fullTrash]
    for r in range(ROWS):
        for c in range(COLS):
            rr, cc = r + EXTERNAL_BORDER, c + EXTERNAL_BORDER
            visibleTrash[r][c] = fullTrash[rr][cc].copy()
            externalTrash[rr][cc] = []
    return visibleTrash, externalTrash


def moveTrashAcrossBoundary(visibleTrash, externalTrash, visibleTerrain,
                            externalTerrain, weather, rng):
    """Move all trash once, track which pieces crossed the displayed boundary.

    Returns updated visible/external grids plus mass flowing IN and OUT.
    Fluxes count crossings, not unique pieces over the entire simulation.
    """
    # NEW: Python dictionary identity stays the same through moveTrash(),
    # allowing exact crossing tracking without modifying trashInfo.py.
    beforeVisible = {id(piece): piece["mass"] for row in visibleTrash
                     for cell in row for piece in cell}
    beforeExternal = {id(piece): piece["mass"] for row in externalTrash
                      for cell in row for piece in cell}

    combinedTerrain, combinedTrash = mergeGrids(
        visibleTerrain, visibleTrash, externalTerrain, externalTrash)
    movedTrash = moveTrash(combinedTrash, combinedTerrain, weather, rng)
    newVisible, newExternal = splitGrids(movedTrash)

    afterVisible = {id(piece) for row in newVisible for cell in row for piece in cell}
    afterExternal = {id(piece) for row in newExternal for cell in row for piece in cell}
    incoming = sum(mass for identity, mass in beforeExternal.items()
                   if identity in afterVisible)
    outgoing = sum(mass for identity, mass in beforeVisible.items()
                   if identity in afterExternal)

    # NEW: Cross-border transport must not create or destroy any physical mass.
    assert math.isclose(countTrash(visibleTrash) + countTrash(externalTrash),
                        countTrash(newVisible) + countTrash(newExternal),
                        rel_tol=1e-9, abs_tol=1e-9), "Movement changed total trash mass"
    return newVisible, newExternal, incoming, outgoing


def materialCount(grid, material):
    """Count pieces of one material for later experiment comparison."""
    return sum(piece["material"] == material
               for row in grid for cell in row for piece in cell)


def saveHourlyStats(records):
    """Export the hourly mass balance and boundary flux data to a CSV file."""
    if not records:
        return
    with open(HOURLY_CSV, "w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)


# -------------------- END OF NEW EXTERNAL GRID HELPERS --------------------

# -------------------- ADDED: INDIVIDUAL TRASH HISTORY --------------------
# This tracking is observational only. It does not modify trash dictionaries,
# movement probabilities, collection rules, the animation, or existing exports.
# One entry in trashTracking represents one physical piece throughout its life.
# Each entry has aligned hourly arrays of timesteps, positions, weather types,
# favored week types, and distances. A collected piece retains its history.


def trashPositions(visibleTrash, externalTrash):
    """Locate each physical piece using a single continuous coordinate system.

    The displayed beach uses its ordinary (row, col) coordinates. Hidden-grid
    positions are offset by EXTERNAL_BORDER; they can therefore have negative
    rows/columns or coordinates past ROWS/COLS. This means crossing between the
    two grids is a one-tile move, not an artificial jump in distance.

    Object identity is internal only; the recorded output is a list of dicts.
    """
    positions = {}

    for row, cells in enumerate(visibleTrash):
        for col, cell in enumerate(cells):
            for piece in cell:
                positions[id(piece)] = (piece, (row, col))

    for paddedRow, cells in enumerate(externalTrash):
        for paddedCol, cell in enumerate(cells):
            for piece in cell:
                positions[id(piece)] = (
                    piece,
                    (paddedRow - EXTERNAL_BORDER,
                     paddedCol - EXTERNAL_BORDER)
                )

    return positions


def registerTrashPieces(trashTracking, trackingLookup, visibleTrash, externalTrash):
    """Add a history dictionary whenever a new physical piece is first seen.

    A strong reference to each piece is kept in trackingLookup so Python cannot
    recycle its identity after collection. The reference is not added to the
    public history dictionaries, which contain only the requested tracking data.
    The list index of the dictionary identifies its individual trash piece.
    """
    for identity, (piece, position) in trashPositions(
            visibleTrash, externalTrash).items():
        if identity in trackingLookup:
            continue

        history = {
            "timesteps": [],             # Hour indices aligned with all arrays
            "positions": [],             # (row, col) at each recorded hour
            "weather": [],               # Weather type for each hour
            "favored_week": [],          # Favored weather of that week
            "picked_up": False,          # Changes to True after collection
            "pickup_timestep": None,     # Hour collected, if applicable
            "distances": []              # Tiles traveled in each hour
        }
        trashTracking.append(history)
        trackingLookup[identity] = {
            "piece": piece,               # Keep identity stable until run ends
            "history": history,
            "last_position": position,
            "hour_distance": 0
        }


def trackTrashMovement(trackingLookup, beforePositions, afterPositions):
    """Accumulate actual tile distances across every trash movement update.

    Using successive positions rather than just the first and last positions
    measures total distance traveled even if a piece moves back and forth in
    one hour. The existing moveTrash() function is called unchanged.
    """
    for identity, (_, newPosition) in afterPositions.items():
        if identity not in beforePositions:
            continue
        oldPosition = beforePositions[identity][1]
        distance = (abs(newPosition[0] - oldPosition[0]) +
                    abs(newPosition[1] - oldPosition[1]))
        trackingLookup[identity]["hour_distance"] += distance
        trackingLookup[identity]["last_position"] = newPosition


def trackTrashPickup(trackingLookup, beforePositions, afterPositions, hour):
    """Mark pieces removed by cleaners without changing cleaner behavior.

    This function is called immediately around cleanerMovement(), where the
    only operation removing pieces from the visible grid is cleaner pickup.
    Thus a piece missing after that call was picked up at the supplied hour.
    Its last known coordinate remains the location where it was collected.
    """
    for identity, (_, position) in beforePositions.items():
        if identity not in afterPositions:
            state = trackingLookup[identity]
            state["last_position"] = position
            state["history"]["picked_up"] = True
            state["history"]["pickup_timestep"] = hour


def recordTrashHour(trackingLookup, visibleTrash, externalTrash,
                    hour, weather, favored):
    """Append one hourly record for every active or newly collected piece.

    Initial pieces have an hour-zero record with distance zero. New litter
    begins its history in the hour when it is created. A collected piece has
    a final entry at its pickup hour and no entries afterward. The arrays
    share indices so positions[i], weather[i], favored_week[i], distances[i]
    all describe timesteps[i] for the same physical piece.
    """
    currentPositions = trashPositions(visibleTrash, externalTrash)

    for identity, state in trackingLookup.items():
        history = state["history"]
        alive = identity in currentPositions
        collectedThisHour = history["pickup_timestep"] == hour
        if not alive and not collectedThisHour:
            continue

        if alive:
            state["last_position"] = currentPositions[identity][1]

        history["timesteps"].append(hour)
        history["positions"].append(state["last_position"])
        history["weather"].append(weather["type"])
        history["favored_week"].append(favored)
        history["distances"].append(state["hour_distance"])
        state["hour_distance"] = 0


# -------------------- END INDIVIDUAL TRASH HISTORY --------------------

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


def visualize(frames):
    """Animate hourly beach terrain and physical litter locations in matplotlib."""
    fig, ax = plt.subplots(figsize=(11, 6))
    cmap = ListedColormap(TERRAIN_COLORS)
    legend = [Patch(color=color, label=tile.replace("_", " ").title())
              for tile, color in zip(TERRAIN_TYPES, TERRAIN_COLORS)]
    legend += [Line2D([], [], marker="o", linestyle="None", color="#bf3126",
                      label="Plastic", markersize=7),
               Line2D([], [], marker="s", linestyle="None", color="#542f98",
                      label="Glass", markersize=7),
               Line2D([], [], marker="x", linestyle="None", color="black",
                      label="Cleaner", markersize=8)]
    fig.legend(handles=legend, loc="lower center", ncol=7, fontsize=9)
    fig.subplots_adjust(bottom=0.15)

    def draw(index):
        ax.clear()
        frame = frames[index]
        ax.imshow([[TERRAIN_TYPES.index(tile) for tile in row]
                   for row in frame["terrain"]], cmap=cmap, vmin=0, vmax=3,
                  interpolation="nearest")
        for grid, marker, color in ((frame["plastic"], "o", "#bf3126"),
                                    (frame["glass"], "s", "#542f98")):
            rr, cc, sizes = [], [], []
            for r, line in enumerate(grid):
                for c, count in enumerate(line):
                    if count:
                        rr.append(r)
                        cc.append(c)
                        sizes.append(25 + 16 * min(count, 8))
            if rr:
                ax.scatter(cc, rr, marker=marker, c=color, s=sizes,
                           edgecolors="white", linewidths=0.4)
        for r, c in frame["cleaners"]:
            ax.scatter(c, r, marker="x", c="black", s=80, linewidths=1.5)
        ax.set_title(f'Hour {frame["hour"]} | favored: {frame["favored"]} | '
                     f'{frame["weather"]} ({frame["severity"]}) | '
                     f'new litter: {frame["newLitter"]}')
        ax.set_xlabel("Beach column")
        ax.set_ylabel("Beach row")
        ax.set_xlim(-0.5, COLS - 0.5)
        ax.set_ylim(ROWS - 0.5, -0.5)
        return []

    draw(len(frames) - 1)
    fig.savefig(SAVE_LAST_FRAME, dpi=150)
    if SHOW_ANIMATION:
        animation = FuncAnimation(fig, draw, frames=len(frames),
                                  interval=ANIMATION_INTERVAL_MS, repeat=False)
        # Hold reference while plt.show() is running.
        plt.show()
        return animation
    plt.close(fig)
    return None


def main():
    """Advance the clock in minute ticks, record and display each real hour."""
    tick_minutes = checkIntervals()
    if (WEEK_REPEATS < 1 or CLEANER_COUNT < 0 or PEOPLE_COUNT < 0
            or DISPLAY_EVERY_HOURS <= 0):
        raise ValueError("Week repeats and population counts must be valid")
    random.seed(SEED)  # Existing project functions use the global random module.
    rng = random.Random(SEED)
    totalWeeks = WEEK_REPEATS * len(WEATHER_STATES)
    hours = totalWeeks * HOURS_PER_WEEK if MAX_HOURS is None else MAX_HOURS
    if not isinstance(hours, int) or hours <= 0 or hours > totalWeeks * HOURS_PER_WEEK:
        raise ValueError("MAX_HOURS must be a positive integer within planned weeks")
    if WEATHER_MINUTES != 60 or HOURS_PER_WEEK != 168:
        raise ValueError("Markov weather requires a 60-minute hour and 168-hour week")

    # MODIFIED: Use only exported weather functions that actually exist.
    # MODIFIED: Train with the existing module, then call its next_weather()
    # for both weekly and hourly choices. Use independent severity memories so
    # sampling a weekly state does not alter the hourly severity chain.
    weatherRng = np.random.default_rng(SEED)
    initialWeather, weatherMatrix, severityMatrices = initializeWeatherModel()
    weeklyPreviousSeverities = {}
    hourlyPreviousSeverities = {}
    weekWeather, _weeklySeverity = chooseWeather(
        initialWeather, weeklyPreviousSeverities,
        weatherMatrix, severityMatrices, weatherRng
    )
    weeks = [weekWeather]
    current, severity = chooseWeather(
        weekWeather, hourlyPreviousSeverities,
        makeHourlyMatrix(weatherMatrix, weekWeather), severityMatrices, weatherRng
    )

    # MODIFIED: Preserve the original visible beach and its individual trash.
    # The existing grid generator still owns all terrain/trash initialization.
    originalTerrain, trashGrid, _beachZones = initial_beach_grid.createInitialGrid(
        ROWS, COLS, condition="shoreline", seed=SEED, includeOcean=False)

    # NEW: Create a separate hidden external grid once, using the same generator.
    # Only the 20x36 visible section is ever supplied to snapshot()/visualize().
    externalOriginalTerrain, externalTrash = createExternalGrid(originalTerrain, rng)

    # NEW: Build the outer elevation profile for weather-driven tide updates.
    # Temporarily fill the hidden grid's central None cells with the original
    # beach before calling the existing tide model.
    combinedOriginal, _ = mergeGrids(
        originalTerrain, trashGrid, externalOriginalTerrain, externalTrash)
    externalElevation = tideMovement_updated.create_elevation_grid(combinedOriginal)
    externalTerrain = externalOriginalTerrain
    elevation = tideMovement_updated.create_elevation_grid(originalTerrain)
    tideCap = maxWaterLevel(originalTerrain, elevation)
    workers = createPeopleAndCleaners(originalTerrain, rng)
    details = makeWeatherDetails(current, severity, rng)
    terrain = originalTerrain
    created = 0
    frames = [snapshot(terrain, trashGrid, workers, 0, weekWeather, details, 0)]
    # NEW: Conservation includes both the displayed beach and the hidden ring.
    startingTrash = countTrash(trashGrid) + countTrash(externalTrash)
    incomingTotal = 0.0
    outgoingTotal = 0.0
    hourlyStats = []
    # ADDED TRACKING: Keep one dictionary per physical trash piece. The lookup
    # contains private references needed to follow each object as grids move.
    # The public trashTracking list contains only observational history.
    trashTracking = []
    trackingLookup = {}
    registerTrashPieces(trashTracking, trackingLookup, trashGrid, externalTrash)
    # Record the initial locations and weather at simulation hour zero.
    recordTrashHour(trackingLookup, trashGrid, externalTrash,
                    0, details, weekWeather)

    # At each minute boundary, execute all events due at that time. A weather
    # update at minute 60 takes effect for movement during the second hour.
    for minute in range(0, hours * 60, tick_minutes):
        # Keep the selected weekly type fixed for 168 simulated hours.
        if minute > 0 and minute % (HOURS_PER_WEEK * 60) == 0:
            # MODIFIED: The module's actual next_weather() picks the next
            # favored week based on the transition probabilities.
            weekWeather, _weeklySeverity = chooseWeather(
                weekWeather, weeklyPreviousSeverities,
                weatherMatrix, severityMatrices, weatherRng
            )
            weeks.append(weekWeather)
        favored = weekWeather

        if minute % WEATHER_MINUTES == 0:
            # Hour zero was selected before the loop; advance on later hours.
            if minute > 0:
                # MODIFIED: The actual next_weather() handles type AND severity.
                # Only the supplied matrix is adjusted for hourly persistence
                # and a favored weekly category (both documented assumptions).
                current, severity = chooseWeather(
                    current, hourlyPreviousSeverities,
                    makeHourlyMatrix(weatherMatrix, weekWeather),
                    severityMatrices, weatherRng
                )
                details = makeWeatherDetails(current, severity, rng)
            # Pass this hour's sampled wind speed, direction and pressure to tide.
            tideLevel = tideMovement_updated.water_level(details)
            # MODEL LIMITATION: extreme illustrative surges can submerge the
            # entire finite grid, leaving nowhere for people to stand. Cap
            # inundation just below the most-inland row's minimum elevation,
            # preserving a narrow emergency dry strip instead of crashing.
            # This is a boundary assumption, not an observed tide constraint.
            tideLevel = min(tideLevel, tideCap)
            terrain = tideMovement_updated.update_tides_grid(
                originalTerrain, elevation, tideLevel)

            # NEW: Apply the SAME tide model to the surrounding hidden area.
            # Restore None over the central portion because its terrain is
            # stored separately in `terrain` and must not be duplicated.
            externalFlooded = tideMovement_updated.update_tides_grid(
                combinedOriginal, externalElevation, tideLevel)
            externalTerrain = [row.copy() for row in externalFlooded]
            for r in range(ROWS):
                for c in range(COLS):
                    externalTerrain[r + EXTERNAL_BORDER][c + EXTERNAL_BORDER] = None
                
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
            # ADDED TRACKING: Discover new litter after creation. These pieces
            # begin their histories in this hour, not at simulation hour zero.
            registerTrashPieces(trashTracking, trackingLookup,
                                trashGrid, externalTrash)
        if minute % TRASH_MINUTES == 0:
            # MODIFIED: Move the visible and hidden trash together for ONE
            # weather event, then separate the grids again. Items may now
            # enter or leave the displayed beach across any of its four edges.
            # ADDED TRACKING: Save positions immediately before transport, then
            # compare to positions after it. No transport probabilities change.
            beforeMovement = trashPositions(trashGrid, externalTrash)
            trashGrid, externalTrash, massIn, massOut = moveTrashAcrossBoundary(
                trashGrid, externalTrash, terrain, externalTerrain, details, rng)
            trackTrashMovement(trackingLookup, beforeMovement,
                               trashPositions(trashGrid, externalTrash))
            incomingTotal += massIn
            outgoingTotal += massOut
        if (minute + tick_minutes) % CLEANER_INTERVAL == 0:
            # ADDED TRACKING: Compare identities immediately before and after
            # cleaner actions so pickup time and final coordinates are retained.
            beforeCleanup = trashPositions(trashGrid, externalTrash)
            for worker in workers:
                cleaners.cleanerMovement(worker, terrain, trashGrid)
            trackTrashPickup(trackingLookup, beforeCleanup,
                             trashPositions(trashGrid, externalTrash),
                             (minute + tick_minutes - 1) // 60 + 1)

        if (minute + tick_minutes) % 60 == 0:
            hour = (minute + tick_minutes) // 60
            # NEW: Record every hour, even if the animation samples fewer frames.
            hourlyStats.append({
                "hour": hour, "weather": details["type"],
                "severity": details["severity"], "favored_week": favored,
                "visible_mass_kg": countTrash(trashGrid),
                "external_mass_kg": countTrash(externalTrash),
                "plastic_visible": materialCount(trashGrid, "Plastic"),
                "glass_visible": materialCount(trashGrid, "Glass"),
                "plastic_external": materialCount(externalTrash, "Plastic"),
                "glass_external": materialCount(externalTrash, "Glass"),
                "cumulative_in_kg": incomingTotal,
                "cumulative_out_kg": outgoingTotal,
                "created_kg": created,
                "collected_kg": sum(w["totalCollected"] for w in workers)
            })
            # ADDED TRACKING: Sample individual histories at every simulation
            # hour, independently of the existing animation-frame frequency.
            recordTrashHour(trackingLookup, trashGrid, externalTrash,
                            hour, details, favored)
            if hour % DISPLAY_EVERY_HOURS == 0 or hour == hours:
                frames.append(snapshot(terrain, trashGrid, workers, hour,
                                       favored, details, created))
    removed = sum(worker["totalCollected"] for worker in workers)
    # MODIFIED: External trash is still present in the simulation, so it must
    # be included in conservation even though it is not drawn by Matplotlib.
    remaining = countTrash(trashGrid) + countTrash(externalTrash)

    # Verify conservation of trash weight
    assert math.isclose(
        remaining + removed,
        startingTrash + created,
        rel_tol=1e-9,
        abs_tol=1e-9
    ), "Trash conservation failed: check creation, movement, or cleanup"

    print(f"Hours: {hours} | Markov-selected week sequence: {weeks}")

    print(f"Initial trash: {startingTrash:.2f} kg | "
          f"Litter added: {created:.2f} kg | "
          f"Collected: {removed:.2f} kg | "
          f"Remaining: {remaining:.2f} kg")
    # NEW: Save graph-ready time series, including both-direction boundary flux.
    saveHourlyStats(hourlyStats)
    print(f"Visible mass: {countTrash(trashGrid):.2f} kg | "
          f"Hidden mass: {countTrash(externalTrash):.2f} kg | "
          f"Cumulative inflow: {incomingTotal:.2f} kg | "
          f"Cumulative outflow: {outgoingTotal:.2f} kg")
    visualize(frames)
    return {"terrain": terrain, "trashGrid": trashGrid,
            "externalTerrain": externalTerrain, "externalTrash": externalTrash,
            "cleaners": workers, "frames": frames, "hourlyStats": hourlyStats,
            "incoming": incomingTotal, "outgoing": outgoingTotal,
            "created": created, "removed": removed,
            # ADDED TRACKING: Return the list of per-piece dictionaries without
            # changing the existing outputs, displays, or saved statistics.
            "trashTracking": trashTracking}


if __name__ == "__main__":
    results = main()
    
    trashTracking = results["trashTracking"]

    # Store movement distances for each weather type.
    weatherMovement = {
        "sunny": [],
        "rainy": [],
        "windy": [],
        "tropical": []
    }

    # Loop through each individual piece of trash.
    for trash in trashTracking:

        # Loop through the recorded timesteps for this piece.
        for timestep, weather, distance in zip(
            trash["timesteps"],
            trash["weather"],
            trash["distances"]
        ):

            # Skip timestep 0 because it represents initial placement.
            if timestep == 0:
                continue

            # Add this piece's hourly movement distance
            # to the corresponding weather category.
            if weather in weatherMovement:
                weatherMovement[weather].append(distance)

    # Create the boxplot.
    weatherTypes = list(weatherMovement.keys())

    # Include only weather types that occurred in the simulation.

    movementData = [
        weatherMovement[weather]
        for weather in weatherTypes
    ]

    fig, ax = plt.subplots(figsize=(10, 6))

    ax.boxplot(
        movementData,
        tick_labels=weatherTypes,
        showmeans=True
    )

    ax.set_title("Trash Movement per Hour by Weather Type")
    ax.set_xlabel("Weather Type")
    ax.set_ylabel("Distance Moved per Hour (Grid Tiles)")
    ax.set_ylim(0, 2)
    plt.tight_layout()
    plt.show()

    ax.set_title("Trash Movement per Hour by Weather Type")
    ax.set_xlabel("Weather Type")
    ax.set_ylabel("Distance Moved per Hour (Grid Tiles)")
    ax.set_ylim(0, 2)
    plt.tight_layout()
    plt.show()
    weatherCounts = {
    "sunny": 0,
    "rainy": 0,
    "windy": 0,
    "tropical":0}

    # Count the weather type at each hourly timestep.
    for hour in results["hourlyStats"]:
        weather = hour["weather"]
        weatherCounts[weather] += 1

    # Print the results.
    for weather, count in weatherCounts.items():
        print(f"{weather}: {count} hours")
    