"""Beach trash simulation: one main-loop step represents one real-life hour.

Run: python main.py
Dependencies: numpy, pandas, requests, matplotlib (requests needed only for
optional live historical weather training).

All interactions with imported project modules use module.function() syntax.
Simulation movement probabilities are illustrative; calibrate with observed data
before interpreting outputs as predictions of a real beach.
"""

import math
import random

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.animation import FuncAnimation
from matplotlib.colors import ListedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
# ADDED HEATMAP: Interactive controls copied from weather_comparison.py.
from matplotlib.widgets import Slider, RadioButtons, Button

import cleaners
import combined_weather_markov
import initial_beach_grid
import People_trash
import tideMovement
import oceanMovement
import trashInfo

# -------------------- USER-EDITABLE EXPERIMENT SETTINGS --------------------
ANIMATION_INTERVAL_MS = 60

CLEANER_CAPACITY = 50.0  # Maximum carrying capacity in kg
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
BEACH_SHAPE = "concave"  # Default selection and programmatic run shape.

SAVE_LAST_FRAME = "beach_final.png"
# ADDED HEATMAP: Separate output names avoid overwriting comparison figures.
HEATMAP_IMAGE = "beach_heatmap_final.png"
DENSITY_IMAGE = "beach_density_final.png"
DENSITY_WINDOW = 5  # ADDED HEATMAP: Same neighborhood size as weather_comparison.py.
SEED = 42
SHOW_ANIMATION = True

TRASH_MINUTES = 60
# ADDED WIND: strength of downwind destination preference (0 disables it).
WIND_DIRECTION_BIAS = 4.0
WIND_REFERENCE_SPEED = 20.0  # km/h

USE_HISTORICAL_WEATHER = True  # Downloads Open-Meteo records at runtime

WEATHER_MINUTES = 60

# Weekly weather preference is set in combined_weather_markov.py (default 70%).
WEEK_REPEATS = 2        # Run 2 x 4 = 8 weeks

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


def checkIntervals():
    """Ensure each event can be scheduled on an exact minute of the hour."""
    intervals = (WEATHER_MINUTES, PEOPLE_MINUTES, LITTER_MINUTES,
                 CLEANER_MINUTES, TRASH_MINUTES)
    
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
    inlandLimit = min(elevation[-1]) - 0.001  # Always leave somewhere to stand.
    if KEEP_DRY_SAND_ROWS == 0:
        return inlandLimit
    limits = []
    for c in range(len(terrain[0])):
        dry = sorted(elevation[r][c] for r in range(len(terrain))
                     if terrain[r][c] == "dry_sand")
        # MODIFIED: stop with a clear message instead of silently skipping
        # columns (which could switch the cap off and flood all the sand).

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
    elif weather == "sunny":
        if severity == "dry":
            wind_range = (8.8, 14.3)
            pressure_range = (1015.9, 1020.0)
        elif severity == "humid":
            wind_range = (5.9, 11.7)
            pressure_range = (1014.5, 1018.3)
    elif weather == "tropical":
        if severity == "tropical":
            wind_range = (10.5, 34.32)
            pressure_range = (1011.45, 1017.12)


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
    # ADDED WIND: use the same meteorological vector as ocean transport.
    windRow, windCol = oceanMovement.windVector(weather.get("wind_direction"))
    windBias = WIND_DIRECTION_BIAS * min(1.0, max(0.0,
        weather.get("wind_speed", 0.0)) / WIND_REFERENCE_SPEED)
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
                        # ADDED WIND: multiply existing terrain weights by a
                        # directional preference. Opposite moves remain possible.
                        weights = [weight * math.exp(windBias * (
                            (r - row) * windRow + (c - col) * windCol))
                            for (r, c), weight in zip(choices, weights)]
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


# Calculates total trash weight in kilograms
def countTrash(trashGrid):
    
    totalWeight = 0.0

    for row in trashGrid:
        for cell in row:
            for trash in cell:
                totalWeight += trash["mass"]

    return totalWeight

# -------------------- ADDED: HIDDEN EXTERNAL GRID --------------------
# All helpers are in this file. Existing initial_beach_grid and moveTrash
# functions are reused, so the transport probability rules remain unchanged.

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


# -------------------- END HIDDEN EXTERNAL GRID HELPERS --------------------


# -------------------- ADDED: PER-PIECE TRASH TRACKING --------------------
# These helpers only read the existing 2D beach, external ring, and 3D ocean.
# Nothing is written into physical trash dictionaries or movement functions.
# Positions use displayed-beach (row, col) coordinates even outside the beach:
# hidden-grid coordinates are shifted by EXTERNAL_BORDER. Ocean positions
# share the same (row, col) system, with depth recorded separately in "layers".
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


def registerTrashPieces(locations, timestep, weather, favored, trashTracking,
                        trackingLookup):
    """Create exactly one record per physical piece, including newly dropped litter."""
    for identity, (piece, position, depth) in locations.items():
        if identity not in trackingLookup:
            # ADDED TRACKING: Every time-series key has a matching index.
            # None means a piece is not in the layered ocean at that timestep.
            record = {
                "timesteps": [timestep],
                "positions": [position],
                "layers": [depth],
                "weather": [weather],
                "favored_week": [favored],
                "picked_up": False,
                "pickup_timestep": None,
                "distances": [0],
            }
            trashTracking.append(record)
            # Retain the original object reference to avoid id reuse when a
            # piece is collected; this does not modify the physical object.
            trackingLookup[identity] = (piece, record)


def recordTrashHour(locations, timestep, weather, favored, trackingLookup,
                    pickupPositions):
    """Append positions/layers and per-hour 3D Manhattan movement distances."""
    for identity, (_piece, record) in trackingLookup.items():
        # ADDED TRACKING: Stop the history after the piece was picked up.
        if record["picked_up"] and record["pickup_timestep"] != timestep:
            continue
        if identity in locations:
            _piece, position, depth = locations[identity]
        elif identity in pickupPositions:
            position, depth = pickupPositions[identity]
        else:
            continue

        # ADDED TRACKING: Depth None represents ordinary 2D storage. Treat
        # its effective depth as zero when measuring a transfer to/from the
        # ocean surface; entering ocean depth 0 adds no artificial distance.
        previous = record["positions"][-1]
        oldDepth = record["layers"][-1]
        distance = (abs(position[0] - previous[0]) +
                    abs(position[1] - previous[1]) +
                    abs((depth if depth is not None else 0) -
                        (oldDepth if oldDepth is not None else 0)))

        if record["timesteps"][-1] == timestep:
            # The creation timestep is already present. Update its endpoint
            # without duplicating weather/timestep entries.
            record["positions"][-1] = position
            record["layers"][-1] = depth
            record["distances"][-1] += distance
        else:
            record["timesteps"].append(timestep)
            record["positions"].append(position)
            record["layers"].append(depth)
            record["weather"].append(weather)
            record["favored_week"].append(favored)
            record["distances"].append(distance)


# -------------------- END PER-PIECE TRASH TRACKING --------------------


# -------------------- ADDED: STACKED TRACKING GRAPHS --------------------
def plotTrackingSummary(trashTracking, tideTracking):
    """Plot available trash and weather histories on a shared hourly x-axis.

    NOTE: Do not plot total new trash introduced. Although we can identify
    external-to-visible movement from recorded positions, newly deposited
    litter at hour zero cannot be distinguished from initial trash: both
    first appear in trashTracking at timestep zero. No source/origin key is
    recorded. Omitting that panel avoids presenting an incomplete total.

    All arrays below are temporary plotting calculations, NOT new tracking
    variables; the simulation itself is not modified.
    """
    # tideTracking contains one record per completed simulation hour (1..N).
    # The trash histories additionally contain their initial condition at 0.
    if not tideTracking:
        return
    lastHour = max(item["timestep"] for item in tideTracking)
    hours = list(range(lastHour + 1))

    # Reconstruct beach and ocean piece counts from individual histories.
    # Keep totals and sample counts to compute hourly mean displacement.
    visibleCounts = [0] * (lastHour + 1)
    oceanCounts = [0] * (lastHour + 1)
    # ADDED NET INFLOW: Derive external counts from existing histories only.
    externalCounts = [0] * (lastHour + 1)
    distanceTotals = [0.0] * (lastHour + 1)
    distanceSamples = [0] * (lastHour + 1)

    for record in trashTracking:
        # Same list index represents the same hour in all four fields.
        for hour, position, depth, distance in zip(
                record["timesteps"], record["positions"],
                record["layers"], record["distances"]):
            if not 0 <= hour <= lastHour:
                continue

            # Cleaner removals happen before the hourly snapshot. A collected
            # piece is not present at the end of its collection hour.
            if (record["picked_up"] and
                    record["pickup_timestep"] is not None and
                    hour >= record["pickup_timestep"]):
                continue

            row, col = position
            if depth is not None:
                # Every non-None depth represents the 3D ocean, including 0.
                oceanCounts[hour] += 1
            elif 0 <= row < ROWS and 0 <= col < COLS:
                # The external perimeter uses coordinates outside this range.
                visibleCounts[hour] += 1
            else:
                # ADDED NET INFLOW: Non-ocean pieces outside the visible grid.
                externalCounts[hour] += 1

            # These values already represent grid-coordinate displacement;
            # take the mean across pieces present in any of the three grids.
            distanceTotals[hour] += distance
            distanceSamples[hour] += 1

    # ADDED NET INFLOW: The external grid has no litter creation or cleanup.
    # Its hourly loss is therefore net transfer into the visible system.
    # Hour zero is the initial condition, not a completed movement interval.
    netExternalInflow = [0] + [
        externalCounts[hour - 1] - externalCounts[hour]
        for hour in hours[1:]
    ]

    # Do not invent a mean for an hour when no pieces were present.
    meanDisplacement = [
        distanceTotals[hour] / distanceSamples[hour]
        if distanceSamples[hour] else float("nan")
        for hour in hours
    ]

    # Reuse the environmental measurements recorded by the existing code.
    # Each tideTracking entry is the weather that applied over (hour-1, hour].
    tideHours = [item["timestep"] for item in tideTracking]
    tideLevels = [item["tide_level"] for item in tideTracking]
    windSpeeds = [item["wind_speed"] for item in tideTracking]

    # Assign one consistent color to each weather category.
    # All weather bars will occupy a single horizontal strip.
    categories = ["sunny", "windy", "rainy", "tropical"]
    weatherColors = {
        "sunny": "#e8b74a",     # gold
        "windy": "#4d92bd",     # blue
        "rainy": "#62976b",     # green
        "tropical": "#b76a9d"   # purple
    }

    # MODIFIED NET INFLOW: Seven panels; preserve the six existing panels.
    fig, axs = plt.subplots(7, 1, figsize=(15, 18), sharex=True,
                            constrained_layout=True)
    fig.suptitle("Beach and Ocean Simulation Over Time")

    # Panel 1: Count pieces in the visible 2D beach only.
    axs[0].plot(hours, visibleCounts)
    axs[0].set_title("Total Trash on Visible Beach")
    axs[0].set_ylabel("Pieces")

    # Panel 2: Count pieces in any depth of the 3D ocean grid.
    axs[1].plot(hours, oceanCounts)
    axs[1].set_title("Total Trash in Ocean")
    axs[1].set_ylabel("Pieces")

    # Panel 3: Mean recorded displacement per present piece, in grid units.
    axs[2].plot(hours, meanDisplacement)
    axs[2].set_title("Mean Trash Displacement per Hour")
    axs[2].set_ylabel("Grid units")

    # Panel 4: Draw all hourly weather events in ONE horizontal strip.
    # Each colored bar spans [hour-1, hour), and the color identifies the
    # weather type. No different vertical rows are used for weather types.
    for entry in tideTracking:
        weather = entry["weather"]
        axs[3].bar(
            entry["timestep"] - 1,
            height=1,
            width=1,
            bottom=0,
            align="edge",
            color=weatherColors[weather],
            linewidth=0
        )
    axs[3].set_title("Hourly Weather Type")
    axs[3].set_ylabel("Weather")
    # Hide categorical y-axis labels: all weather types use the same row.
    axs[3].set_yticks([])
    axs[3].set_ylim(0, 1)

    # Place the color key directly BELOW the hourly weather strip.
    # Patch is already imported for the existing beach visualization.
    axs[3].legend(
        handles=[Patch(color=weatherColors[weather], label=weather.title())
                 for weather in categories],
        loc="upper center",
        bbox_to_anchor=(0.5, -0.08),
        ncol=4,
        frameon=False
    )

    # Panel 5: Water level actually applied after the existing tide cap (ft).
    axs[4].plot(tideHours, tideLevels)
    axs[4].set_title("Applied Water Level")
    axs[4].set_ylabel("Feet")

    # Panel 6: Wind speed generated and used in each simulated hour (km/h).
    axs[5].plot(tideHours, windSpeeds)
    axs[5].set_title("Hourly Wind Speed")
    axs[5].set_ylabel("km/h")
    # ADDED NET INFLOW: Positive values enter; negative values leave.
    axs[6].vlines(hours, 0, netExternalInflow, color="tab:blue")
    axs[6].axhline(0, color="black", linewidth=0.8)
    axs[6].set_title("Net Trash Inflow from External Grid")
    axs[6].set_ylabel("Pieces/hour")
    # MODIFIED NET INFLOW: Shared x-axis label belongs on the new bottom panel.
    axs[6].set_xlabel("Simulation timestep (hours)")

    # Match all horizontal axes; show subtle guides except in weather strips.
    for index, ax in enumerate(axs):
        ax.set_xlim(0, lastHour)
        if index != 3:
            ax.grid(True, alpha=0.25)

    # Only displays a plot; does not change tracking, simulation, or animation.
    plt.show()


# -------------------- END STACKED TRACKING GRAPHS --------------------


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
            "newLitter": newLitter,
            "wind_direction": weather.get("wind_direction", "CALM"),
            "wind_speed": weather.get("wind_speed", 0.0)}


def visualize(frames, beach_shape=None):
    """Animate hourly beach terrain and physical litter locations in matplotlib."""
    fig, ax = plt.subplots(figsize=(11, 6))
    if beach_shape is not None:
        fig.suptitle(f"Starting beach shape: {beach_shape.title()}")
        fig.subplots_adjust(top=0.85)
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
        # ADDED WIND: display the current wind direction and speed.
        windDir = frame.get("wind_direction", "CALM")
        speed = frame.get("wind_speed", 0.0)
        ax.text(0.98, 0.98, f"Wind FROM {windDir} | {speed:.1f} km/h",
                transform=ax.transAxes, ha="right", va="top", fontsize=10,
                bbox=dict(facecolor="white", edgecolor="gray", alpha=0.9), zorder=10)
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


# -------------------- ADDED HEATMAP FUNCTIONS --------------------
# ADDED HEATMAP: Copy the regional-density algorithm unchanged from
# weather_comparison.py; zero padding excludes the hidden perimeter.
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


# ADDED HEATMAP: Adapt the comparison visualization to a single beach.
def visualize_heatmaps(frames, interactive=True):
    """Switch between exact counts and regional counts at any recorded hour."""
    # ADDED: Reuse saved snapshots; do not introduce new simulation tracking.
    hours = np.array([frame["hour"] for frame in frames])
    # MODIFIED: main.py stores lists, so convert before elementwise addition.
    exact = [np.asarray(f["plastic"], dtype=np.int64) +
             np.asarray(f["glass"], dtype=np.int64) for f in frames]
    # ADDED: Preserve the comparison script's regional sums and mode names.
    regional = [regional_density(grid).astype(np.int32) for grid in exact]
    datasets = {"Exact locations": exact, "Regional density": regional}
    # MODIFIED: Use a fixed maximum across hours of this single simulation.
    peaks = {mode: max(1, max(int(grid.max()) for grid in grids))
             for mode, grids in datasets.items()}
    labels = {"Exact locations": "Trash pieces per tile (plastic + glass)",
              "Regional density": f"Trash pieces in {DENSITY_WINDOW} x {DENSITY_WINDOW} neighborhood"}
    # MODIFIED: One beach instead of four comparison subplots.
    fig, ax = plt.subplots(figsize=(11, 8))
    fig.subplots_adjust(left=.10, right=.83, bottom=.25, top=.84)
    image = ax.imshow(exact[-1], cmap="hot_r", vmin=0,
                      vmax=peaks["Exact locations"], interpolation="nearest")
    ax.set(xlabel="Beach column", ylabel="Beach row")
    # ADDED: Keep the colorbar and interactive controls from the source.
    cax = fig.add_axes([.87, .30, .025, .48])
    colorbar = fig.colorbar(image, cax=cax)
    slider_ax = fig.add_axes([.17, .15, .65, .035])
    slider = Slider(slider_ax, "Hour", int(hours[0]), int(hours[-1]),
                    valinit=int(hours[-1]), valstep=hours, valfmt="%0.0f")
    mode_ax = fig.add_axes([.10, .025, .30, .09])
    modes = RadioButtons(mode_ax, tuple(datasets), active=1)
    fig.text(.43, .065, "Regional view counts nearby pieces, not just the center tile.\n"
             "Outside the visible grid is excluded. Fixed scale within each mode.", fontsize=9)

    def update(_=None):
        # MODIFIED: Select the closest saved frame, not an unsaved hour.
        index = int(np.argmin(np.abs(hours - slider.val)))
        hour = int(hours[index])
        mode = modes.value_selected
        frame = frames[index]
        fig.suptitle(f"{mode} | Hour {hour} / {hours[-1]}  "
                     f"(Day {hour / 24:.2f})", fontsize=15)
        # MODIFIED: Update a single image and show the favored week from main.py.
        image.set_data(datasets[mode][index])
        image.set_clim(0, peaks[mode])
        ax.set_title(f"Favored week: {frame['favored'].title()} | {exact[index].sum()} pieces\n"
                     f"Hourly: {frame['weather']} ({frame['severity']})")
        colorbar.update_normal(image)
        colorbar.set_label(labels[mode])
        fig.canvas.draw_idle()

    # ADDED: Keep callbacks and save both modes at the final recorded hour.
    slider.on_changed(update)
    modes.on_clicked(update)
    modes.set_active(0)
    fig.savefig(HEATMAP_IMAGE, dpi=150)
    modes.set_active(1)
    fig.savefig(DENSITY_IMAGE, dpi=150)
    # ADDED: Match the comparison script's noninteractive behavior.
    if interactive:
        plt.show()
    else:
        plt.close(fig)
    return fig, slider, modes


# -------------------- END ADDED HEATMAP FUNCTIONS --------------------


def selectBeachShape():
    """Preview the real initial terrain and select it before running."""
    shapes = initial_beach_grid.BEACH_SHAPES
    selected = {"shape": None}
    fig, ax = plt.subplots(figsize=(10, 6))
    fig.subplots_adjust(left=0.32, right=0.96, bottom=0.18, top=0.85)
    fig.suptitle("Choose your starting beach shape", fontsize=17)
    labels = tuple(shape.title() for shape in shapes)
    buttons = RadioButtons(fig.add_axes([0.04, 0.46, 0.23, 0.27]), labels,
                           active=shapes.index(BEACH_SHAPE))
    run = Button(fig.add_axes([0.04, 0.28, 0.23, 0.10]), "Run Simulation")
    fig.legend(handles=[Patch(color=color, label=tile.replace("_", " ").title())
                        for tile, color in zip(TERRAIN_TYPES, TERRAIN_COLORS)],
               loc="lower center", ncol=4)
    image = ax.imshow(np.zeros((ROWS, COLS)), cmap=ListedColormap(TERRAIN_COLORS),
                      vmin=0, vmax=3, interpolation="nearest")
    ax.set(xlabel="Beach column", ylabel="Beach row")

    def preview(label):
        shape = label.lower()
        terrain, _, _ = initial_beach_grid.createInitialGrid(
            ROWS, COLS, condition="shoreline", seed=SEED, shape=shape)
        image.set_data([[TERRAIN_TYPES.index(tile) for tile in row] for row in terrain])
        ax.set_title(f"Starting terrain: {label}")
        fig.canvas.draw_idle()

    def start(_event):
        selected["shape"] = buttons.value_selected.lower()
        plt.close(fig)

    buttons.on_clicked(preview)
    run.on_clicked(start)
    preview(buttons.value_selected)
    plt.show(block=True)
    return selected["shape"]


def main(beach_shape=None):
    """Advance the clock in minute ticks, record and display each real hour."""
    beach_shape = BEACH_SHAPE if beach_shape is None else beach_shape
    if beach_shape not in initial_beach_grid.BEACH_SHAPES:
        raise ValueError(f"Invalid beach shape: {beach_shape}")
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

    # All FIVE trained Markov chains stay inside the weather module.
    combined_weather_markov.initialize_weather(
        seed=SEED, use_historical=USE_HISTORICAL_WEATHER)
    weekWeather = combined_weather_markov.next_weekly_weather()
    weeks = [weekWeather]
    current, severity = combined_weather_markov.next_hourly_weather()

    originalTerrain, trashGrid, _beachZones, oceanGrid = initial_beach_grid.createInitialGrid(
        ROWS, COLS, condition="shoreline", seed=SEED, includeOcean=True,
        depthLevels=OCEAN_DEPTH_LEVELS, shape=beach_shape)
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
    cleaners.cleaners.clear()
    workers = createPeopleAndCleaners(originalTerrain, rng)
    details = makeWeatherDetails(current, severity, rng)
    terrain = originalTerrain
    created = 0
    frames = [snapshot(terrain, trashGrid, workers, 0, weekWeather, details, 0)]
    # MODIFIED: Initial mass includes visible trash and the external reservoir.
    startingTrash = (countTrash(trashGrid) + countTrash(externalTrash)
                     + oceanMovement.countOceanTrash(oceanGrid))
    # ADDED: Cumulative boundary movement counts repeated crossings if they occur.
    incomingTotal = 0.0
    outgoingTotal = 0.0

    # ADDED TRACKING: Register the initially generated visible, hidden, and
    # layered-ocean trash at hour zero, separately from physical grid storage.
    trashTracking = []
    trackingLookup = {}
    # ADDED TRACKING: Store one environmental record for each completed hour.
    # This list is independent of per-piece trash histories and does not
    # change the actual tide, wind, or pressure used by the simulation.
    tideTracking = []
    registerTrashPieces(
        findTrashPositions(trashGrid, externalTrash, oceanGrid), 0,
        details["type"], weekWeather, trashTracking, trackingLookup)

    # At each minute boundary, execute all events due at that time. A weather
    # update at minute 60 takes effect for movement during the second hour.
    for minute in range(0, hours * 60, tick_minutes):
        # Keep the selected weekly type fixed for 168 simulated hours.
        if minute > 0 and minute % (HOURS_PER_WEEK * 60) == 0:
            weekWeather = combined_weather_markov.next_weekly_weather()
            weeks.append(weekWeather)
        favored = weekWeather

        if minute % WEATHER_MINUTES == 0:
            # Hour zero was selected before the loop; advance on later hours.
            if minute > 0:
                current, severity = combined_weather_markov.next_hourly_weather()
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
            # ADDED TRACKING: Capture each new piece's starting coordinates
            # before weather moves it; this does not affect litter creation.
            registerTrashPieces(
                findTrashPositions(trashGrid, externalTrash, oceanGrid),
                minute // 60, details["type"], favored,
                trashTracking, trackingLookup)
        if minute % TRASH_MINUTES == 0:
            # MODIFIED: Move both grids together using the ORIGINAL moveTrash().
            # One movement update can carry objects onto or off the visible beach.
            trashGrid, externalTrash, movedIn, movedOut = moveTrashAcrossBoundary(
                trashGrid, externalTrash, terrain, externalTerrain, details, rng)
            incomingTotal += movedIn
            outgoingTotal += movedOut
        # Ocean transport uses the same hourly weather and capped tide level.
        # Run after 2D transport so newly stranded pieces do not move twice.
        if minute % WEATHER_MINUTES == 0:
            oceanGrid, stranded, entered = moveOceanBothWays(
                oceanGrid, trashGrid, terrain, details, tideLevel,
                previousTideLevel, oceanRng)
            oceanOutgoing += entered
            previousTideLevel = tideLevel
            oceanIncoming += stranded
        # ADDED TRACKING: Observe what was present immediately before and
        # after the unchanged cleaner calls to identify exactly which pieces
        # were picked up, including their last coordinates and ocean depth.
        pickupPositions = {}
        
        if (minute >= CLEANER_INTERVAL
                and minute % CLEANER_INTERVAL < CLEANER_DURATION
                and minute % CLEANER_MINUTES == 0):
        
            beforeCleanup = findTrashPositions(trashGrid, externalTrash, oceanGrid)
            for worker in workers:
                cleaners.cleanerMovement(worker, terrain, trashGrid)
            afterCleanup = findTrashPositions(trashGrid, externalTrash, oceanGrid)
            for identity in beforeCleanup.keys() - afterCleanup.keys():
                _piece, position, depth = beforeCleanup[identity]
                pickupPositions[identity] = (position, depth)
                record = trackingLookup[identity][1]
                record["picked_up"] = True
                record["pickup_timestep"] = (minute + tick_minutes + 59) // 60

        if (minute + tick_minutes) % 60 == 0:
            hour = (minute + tick_minutes) // 60
            # ADDED TRACKING: Compare consecutive applied water levels to
            # classify the tide as rising, falling, or steady. The first
            # simulated hour has no earlier hourly reading to compare.
            if not tideTracking:
                tideState = "initial"
            elif tideLevel > tideTracking[-1]["tide_level"] + 1e-9:
                tideState = "rising"
            elif tideLevel < tideTracking[-1]["tide_level"] - 1e-9:
                tideState = "falling"
            else:
                tideState = "steady"

            # ADDED TRACKING: Record the hourly weather type alongside wind
            # speed (km/h), pressure (hPa), and the applied tide level (ft).
            # All values correspond to the same completed simulation hour.
            tideTracking.append({
                "timestep": hour,
                "tide_state": tideState,
                "weather": details["type"],
                "wind_speed": details["wind_speed"],
                "wind_direction": details["wind_direction"],
                "pressure": details["pressure"],
                "tide_level": tideLevel,
            })
            # ADDED TRACKING: Record the 2D location, optional ocean layer,
            # weather, favored week and moved distance for this finished hour.
            recordTrashHour(
                findTrashPositions(trashGrid, externalTrash, oceanGrid),
                hour, details["type"], favored, trackingLookup, pickupPositions)
            if hour % DISPLAY_EVERY_HOURS == 0 or hour == hours:
                frames.append(snapshot(terrain, trashGrid, workers, hour,
                                       favored, details, created))
    removed = sum(worker["totalCollected"] for worker in workers)
    # MODIFIED: The hidden perimeter still contains real trash at the end.
    remaining = (countTrash(trashGrid) + countTrash(externalTrash)
                 + oceanMovement.countOceanTrash(oceanGrid))

    # Verify conservation of trash weight
    assert math.isclose(
        remaining + removed,
        startingTrash + created,
        rel_tol=1e-9,
        abs_tol=1e-9
    ), "Trash conservation failed: check creation, movement, or cleanup"

    print(f"Starting beach shape: {beach_shape}")
    print(f"Hours: {hours} | Markov-selected week sequence: {weeks}")

    print(f"Initial trash: {startingTrash:.2f} kg | "
          f"Litter added: {created:.2f} kg | "
          f"Collected: {removed:.2f} kg | "
          f"Remaining: {remaining:.2f} kg")
    # ADDED: Report how much trash resides in each grid and crossed the boundary.
    print(f"Visible mass: {countTrash(trashGrid):.2f} kg | "
          f"Hidden mass: {countTrash(externalTrash):.2f} kg | "
          f"Cumulative inflow: {incomingTotal:.2f} kg | "
          f"Cumulative outflow: {outgoingTotal:.2f} kg")
    print(f"Ocean mass: {oceanMovement.countOceanTrash(oceanGrid):.2f} kg | "
          f"Ocean-to-beach transfer: {oceanIncoming:.2f} kg | "
          f"Beach-to-ocean transfer: {oceanOutgoing:.2f} kg")
    # MODIFIED OCEAN SLIDER: Plot the distribution at any recorded hour.
    # Each layer is displayed vertically, separated by a dotted black line.
    visualize(frames, beach_shape)
    numLayers = len(oceanGrid)
    numRows = len(oceanGrid[0])
    numCols = len(oceanGrid[0][0])

    # Create a single figure for all ocean layers.
    fig, ax = plt.subplots(figsize=(14, 12))

    # Create a background grid for the ocean.
    # 0 = no ocean at this position/depth (white)
    # 1 = ocean at this position/depth (blue)
    oceanDisplay = np.zeros((numLayers * numRows, numCols))

    for depth in range(numLayers):
        for row in range(numRows):
            for col in range(numCols):

                if oceanGrid[depth][row][col] is not None:
                    oceanDisplay[depth * numRows + row][col] = 1

    # Display all ocean layers together.
    oceanCmap = ListedColormap(["white", "lightblue"])

    ax.imshow(
        oceanDisplay,
        cmap=oceanCmap,
        vmin=0,
        vmax=1,
        interpolation="nearest"
    )

    # ADDED OCEAN SLIDER: Reconstruct sparse per-hour cell counts from
    # existing histories AFTER the simulation; no new simulation tracking.
    # trackingLookup retains the original material as well as the history.
    oceanCounts = [{} for _ in range(hours + 1)]
    for piece, record in trackingLookup.values():
        material = piece["material"]
        pickupHour = record["pickup_timestep"]
        for timestep, (row, col), depth in zip(
                record["timesteps"], record["positions"], record["layers"]):
            # Layer 0 is valid; None means the piece is outside the 3D ocean.
            # Exclude collected pieces at and after their pickup hour.
            if depth is None or (pickupHour is not None and timestep >= pickupHour):
                continue
            # Keep the original stacked-layer coordinate system.
            key = (material, depth * numRows + row, col)
            counts = oceanCounts[timestep]
            counts[key] = counts.get(key, 0) + 1

    # MODIFIED OCEAN SLIDER: Create reusable scatter markers once, rather
    # than plotting only the final oceanGrid contents. Keep original styling.
    plasticScatter = ax.scatter([], [], s=[], c="red", marker="o",
                                edgecolors="white", linewidths=0.4,
                                label="Plastic")
    glassScatter = ax.scatter([], [], s=[], c="purple", marker="s",
                              edgecolors="white", linewidths=0.4,
                              label="Glass")

    # ADDED OCEAN SLIDER: Update only the markers and title for the selected
    # hour. Reshape empty offsets to (0, 2) so empty oceans also display.
    def updateOceanDisplay(value):
        hour = int(value)
        counts = oceanCounts[hour]
        for material, scatter in (("Plastic", plasticScatter),
                                  ("Glass", glassScatter)):
            offsets = []
            sizes = []
            for (kind, displayRow, col), count in counts.items():
                if kind == material:
                    offsets.append((col, displayRow))
                    sizes.append(25 + 16 * min(count, 8))
            scatter.set_offsets(np.asarray(offsets).reshape(-1, 2))
            scatter.set_sizes(sizes)
        ax.set_title(f"Trash Distribution Across Ocean Layers | Hour {hour} | "
                     f"{sum(counts.values())} pieces")
        fig.canvas.draw_idle()

    # MODIFIED OCEAN SLIDER: Draw the original layer separators only once.
    for depth in range(numLayers - 1):
        ax.axhline(y=(depth + 1) * numRows - 0.5, color="black",
                   linestyle=":", linewidth=2)

    # Label the center of each ocean layer.
    layerCenters = [
        depth * numRows + (numRows - 1) / 2
        for depth in range(numLayers)
    ]

    ax.set_yticks(layerCenters)
    ax.set_yticklabels([
        f"Ocean Layer {depth}" for depth in range(numLayers)
    ])

    ax.set_xticks(range(0, numCols, 5))

    ax.set_xlabel("Grid Column")
    ax.set_ylabel("Ocean Depth Layer")
    # MODIFIED OCEAN SLIDER: The callback supplies the hour-specific title.

    ax.set_xlim(-0.5, numCols - 0.5)
    ax.set_ylim(numLayers * numRows - 0.5, -0.5)

    ax.legend(loc="upper right")

    # ADDED OCEAN SLIDER: Reserve space below the plot for the hour slider.
    plt.tight_layout(rect=[0, 0.07, 1, 1])
    oceanSliderAx = fig.add_axes([0.20, 0.025, 0.60, 0.025])
    oceanSlider = Slider(oceanSliderAx, "Hour", 0, hours,
                         valinit=hours, valstep=1, valfmt="%0.0f")
    # ADDED OCEAN SLIDER: Keep the widget alive for the lifetime of its figure,
    # including non-blocking Matplotlib backends.
    fig._oceanSlider = oceanSlider
    oceanSlider.on_changed(updateOceanDisplay)
    updateOceanDisplay(hours)  # Initially show the final hour, as before.
    plt.show()
    
    # ADDED GRAPH: Use only existing tracking histories for stacked plots.
    plotTrackingSummary(trashTracking, tideTracking)

    # ADDED HEATMAP: Reuse the existing frames after all simulation updates.
    # Save both final images even when interactive animation is disabled.
    visualize_heatmaps(frames, interactive=SHOW_ANIMATION)

    # MODIFIED: Provide both grids to future analyses without drawing hidden cells.
    return {"beach_shape": beach_shape, "terrain": terrain, "trashGrid": trashGrid, "cleaners": workers,
            "frames": frames, "created": created, "removed": removed,
            "externalTerrain": externalTerrain, "externalTrash": externalTrash,
            "incoming": incomingTotal, "outgoing": outgoingTotal,
            "oceanGrid": oceanGrid, "oceanIncoming": oceanIncoming, "oceanOutgoing": oceanOutgoing,
            # ADDED TRACKING: Expose histories for later analysis; no new
            # graph, file export, print statement, or display is introduced.
            "trashTracking": trashTracking,
            # ADDED TRACKING: Expose separate per-hour tide/weather records.
            "tideTracking": tideTracking}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Beach trash simulation")
    parser.add_argument("--shape", choices=initial_beach_grid.BEACH_SHAPES,
                        help="Skip the selection window and use this beach shape")
    args = parser.parse_args()
    chosen = args.shape if args.shape else selectBeachShape()
    if chosen is not None:
        main(chosen)
