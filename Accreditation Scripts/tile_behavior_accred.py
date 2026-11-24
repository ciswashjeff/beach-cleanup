"""Beach trash simulation: one main-loop step represents one real-life hour.

Run: python main.py
Dependencies: numpy, pandas, requests, matplotlib (requests needed only for
optional live historical weather training).

All interactions with imported project modules use module.function() syntax.
Simulation movement probabilities are illustrative; calibrate with observed data
before interpreting outputs as predictions of a real beach.
"""

import random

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
WEEK_REPEATS = 2            # Each of the four week types appears twice: 8 weeks.
HOURS_PER_WEEK = 168        # Seven days x 24 hours; don't alter for real weeks.
MAX_HOURS = None            # Optional shorter run, e.g. 48; None = all weeks.
PEOPLE_COUNT = 0
CLEANER_COUNT = 0
CLEANER_VISION = 0
CLEANER_CAPACITY = 0        # Number of trash pieces, not mass.
WEATHER_MINUTES = 60
PEOPLE_MINUTES = 0
LITTER_MINUTES = 60         # One opportunity per person per hour (4% baseline).
CLEANER_MINUTES = 15
TRASH_MINUTES = 60
DISPLAY_EVERY_HOURS = 1
WEEK_BIAS = 3.5             # Multiply odds of the week's favored weather.
KEEP_DRY_SAND_ROWS = 1   # most-inland dry-sand rows that never flood (0 = no limit)
USE_HISTORICAL_WEATHER = False  # True downloads Open-Meteo records at runtime.
SHOW_ANIMATION = True
ANIMATION_INTERVAL_MS = 60
SAVE_LAST_FRAME = "beach_final.png"
CLEANER_DAYS = 30 #How frequently the cleaners will clean the beach
CLEANER_INTERVAL = CLEANER_DAYS * 24 * 60 #in minutes

# These illustrative hourly transitions are NOT estimated from the provided
# historical data, which classifies only one weather type per WEEK. They allow
# a self-contained offline example. To train from data, change the setting above.
WEATHER_STATES = combined_weather_markov.WEATHER_TYPES
EXAMPLE_HOURLY_MATRIX = np.array([
    [0.85, 0.07, 0.02, 0.06],  # rainy -> ...
    [0.08, 0.82, 0.03, 0.07],  # windy -> ...
    [0.12, 0.15, 0.65, 0.08],  # tropical -> ...
    [0.07, 0.07, 0.01, 0.85],  # sunny -> ...
])

# Maps weather severities to modeled wind strengths, direction, and pressure.
# These are explicitly illustrative, not values estimated by the weather API.
WEATHER_ATTRIBUTES = {
    ("rainy", "light"): (9, 1011),
    ("rainy", "medium"): (19, 1007),
    ("rainy", "heavy"): (32, 1001),
    ("windy", "light"): (20, 1011),
    ("windy", "medium"): (32, 1008),
    ("windy", "strong"): (49, 1004),
    ("sunny", "dry"): (5, 1015),
    ("sunny", "humid"): (6, 1013),
    ("tropical", "tropical"): (68, 985),
}
TERRAIN_TYPES = ("water", "wet_sand", "dry_sand", "dirt")
TERRAIN_COLORS = ("#6eb5d6", "#d8b57a", "#f2dba6", "#87a46d")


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
    """Repeat every favored week type exactly WEEK_REPEATS times.

    Shuffling a cycle ensures variety in the order while maintaining balanced
    exposure to all four weather regimes across a complete experiment.
    """
    sequence = []
    for _ in range(WEEK_REPEATS):
        cycle = WEATHER_STATES.copy()
        rng.shuffle(cycle)
        sequence.extend(cycle)
    return sequence


def getWeatherMatrices():
    """Load optional observed weekly chains, otherwise example hourly odds.

    WARNING: weekly-to-hourly probabilities are not equivalent. With historical
    mode, we convert the weekly rows to *relative weights* for a very persistent
    illustrative hourly chain; a genuine hourly chain needs hourly observations.
    """
    if not USE_HISTORICAL_WEATHER:
        return EXAMPLE_HOURLY_MATRIX, {}
    weekly = combined_weather_markov.get_historical_weather()
    _, week_matrix, severity = combined_weather_markov.build_weather_markov_chains(
        weekly, combined_weather_markov.TROPICAL_WEEKS
    )
    hourly = np.zeros((len(WEATHER_STATES), len(WEATHER_STATES)))
    for i, current in enumerate(WEATHER_STATES):
        if current in week_matrix.index:
            weights = np.array([float(week_matrix.loc[current, next_state])
                                if next_state in week_matrix.columns else 0.0
                                for next_state in WEATHER_STATES])
        else:
            weights = np.full(len(WEATHER_STATES), 1.0 / len(WEATHER_STATES))
        # MODIFIED INTEGRATION: Missing tropical observations get a small
        # explicitly assumed chance instead of making tropical impossible.
        weights += 0.01
        weights /= weights.sum()
        hourly[i] = 0.12 * weights
        hourly[i, i] += 0.88
    print("Historical weekly data loaded; hourly persistence is an assumption.")
    return hourly, severity


def chooseNextWeather(current, favored, matrix, severityMatrices, previous, rng):
    """One hourly Markov draw with elevated odds for the current week type."""
    probabilities = matrix[WEATHER_STATES.index(current)].copy()
    probabilities[WEATHER_STATES.index(favored)] *= WEEK_BIAS
    probabilities /= probabilities.sum()  # Guarantee a stochastic row.
    weather = rng.choices(WEATHER_STATES, weights=probabilities, k=1)[0]
    severities = combined_weather_markov.SEVERITY_TYPES[weather]
    if weather == "tropical":
        severity = "tropical"
    elif (weather in severityMatrices and weather in previous and
          previous[weather] in severityMatrices[weather].index):
        row = severityMatrices[weather].loc[previous[weather]]
        severity = rng.choices(severities,
                               weights=[float(row[s]) for s in severities], k=1)[0]
    else:
        # Fallback is uniform when no severity history is available.
        severity = rng.choice(severities)
    previous[weather] = severity
    return weather, severity


def makeWeatherDetails(weather, severity, rng):
    """Convert categorical conditions into inputs for tide and trash rules."""
    wind, pressure = WEATHER_ATTRIBUTES[(weather, severity)]
    return {"type": weather, "severity": severity,
            "wind_speed": wind, "pressure": pressure,
            "wind_direction": rng.choice(("N", "NE", "E", "S", "SW", "W"))}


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


def depositPeopleLitter(terrain, trashGrid, rng):
    """Convert coordinates generated by People_trash into physical trash items.

    MODIFIED INTEGRATION: People_trash.litter is a pending-event list; main.py
    consumes and clears it so no litter event is counted twice. Material and
    physical properties are initialized by trashInfo.trashInfo().
    """
    People_trash.litter.clear()
    People_trash.litterProb(trashGrid)
    count = 0
    for event in People_trash.litter:
        row, col = People_trash.getPos(event)
        if cleaners.isWalkable(row, col, terrain):
            material = rng.choice((trashInfo.plastic, trashInfo.glass))
            trashGrid[row][col].append(trashInfo.trashInfo(material, trashInfo.free))
            count += 1
    People_trash.litter.clear()
    return count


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


def countTrash(trashGrid):
    """Count individual pieces, NOT nonempty cells or total volume."""
    return sum(len(cell) for row in trashGrid for cell in row)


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
    weeks = buildWeekSequence(rng)
    hours = len(weeks) * HOURS_PER_WEEK if MAX_HOURS is None else MAX_HOURS
    if not isinstance(hours, int) or hours <= 0 or hours > len(weeks) * HOURS_PER_WEEK:
        raise ValueError("MAX_HOURS must be a positive integer within planned weeks")
    matrix, severityMatrices = getWeatherMatrices()

    # Keep 2D trash as the sole owner of pieces. The optional 3D ocean grid is
    # intentionally disabled until depth-aware transport and cleanup exist.
    originalTerrain, trashGrid, _beachZones = initial_beach_grid.createInitialGrid(
        ROWS, COLS, condition="shoreline", seed=SEED, includeOcean=False)
    elevation = tideMovement_updated.create_elevation_grid(originalTerrain)
    tideCap = maxWaterLevel(originalTerrain, elevation)
    workers = createPeopleAndCleaners(originalTerrain, rng)
    current = "sunny"
    severity = "dry"
    previousSeverities = {}
    details = makeWeatherDetails(current, severity, rng)
    terrain = originalTerrain
    created = 0
    frames = [snapshot(terrain, trashGrid, workers, 0, weeks[0], details, 0)]
    startingTrash = countTrash(trashGrid)

    # At each minute boundary, execute all events due at that time. A weather
    # update at minute 60 takes effect for movement during the second hour.
    for minute in range(0, hours * 60, tick_minutes):
        favored = weeks[minute // (HOURS_PER_WEEK * 60)]
        if minute % WEATHER_MINUTES == 0:
            current, severity = chooseNextWeather(
                current, favored, matrix, severityMatrices, previousSeverities, rng)
            details = makeWeatherDetails(current, severity, rng)
            tideLevel = tideMovement_updated.water_level(details)
            # MODEL LIMITATION: extreme illustrative surges can submerge the
            # entire finite grid, leaving nowhere for people to stand. Cap
            # inundation just below the most-inland row's minimum elevation,
            # preserving a narrow emergency dry strip instead of crashing.
            # This is a boundary assumption, not an observed tide constraint.
            tideLevel = min(tideLevel, tideCap)
            terrain = tideMovement_updated.update_tides_grid(
                originalTerrain, elevation, tideLevel)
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
        if minute % TRASH_MINUTES == 0:
            trashGrid = moveTrash(trashGrid, terrain, details, rng)
        if (minute + tick_minutes) % CLEANER_INTERVAL == 0:
            for worker in workers:
                cleaners.cleanerMovement(worker, terrain, trashGrid)

        if (minute + tick_minutes) % 60 == 0:
            hour = (minute + tick_minutes) // 60
            if hour % DISPLAY_EVERY_HOURS == 0 or hour == hours:
                frames.append(snapshot(terrain, trashGrid, workers, hour,
                                       favored, details, created))
    removed = sum(worker["totalCollected"] for worker in workers)
    remaining = countTrash(trashGrid)
    assert remaining + removed == startingTrash + created, (
        "Trash conservation failed: check creation, movement, or cleanup")
    print(f"Hours: {hours} | week sequence: {weeks}")
    print(f"Initial trash: {startingTrash} | litter added: {created} | "
          f"collected: {removed} | remaining: {remaining}")
    visualize(frames)
    return {"terrain": terrain, "trashGrid": trashGrid, "cleaners": workers,
            "frames": frames, "created": created, "removed": removed}
            
    # ACCREDITATION HERE!!!
    

def makeSoloTerrain(row, col, terrain_type):
    """Generate an environment containing one terrain type."""

    legit_terrains = ("water", "wet_sand", "dry_sand", "dirt")

    if terrain_type not in legit_terrains:
        raise ValueError("Not a valid terrain type.")

    return [
        [terrain_type for _ in range(col)]
        for _ in range(row)
    ]

def trashpop(terrain, trashpieces=100, seed=42):
    rows = len(terrain)
    cols = len(terrain[0])
    trashGrid = [[[] for _ in range(cols)] for _ in range(rows)]
    rng = random.Random(seed)
    for _ in range(trashpieces):
        row = rng.randrange(rows)
        col = rng.randrange(cols)
        material = rng.choice((trashInfo.plastic, trashInfo.glass))
        indiv_piece = trashInfo.trashInfo(material, trashInfo.free)
        trashGrid[row][col].append(indiv_piece)

    return trashGrid
    
    for _ in range(trashpieces):
        row = rng.randrange(rows)
        col = rng.randrange(cols)
        trash_mat = rng.choice((trashInfo.plastic, trashInfo.glass))
        indiv_piece = trashInfo.trashInfo(material, trashInfo.free)
        trashGrid[row][col].append(indiv_piece)
        
    return trashGrid    

def getTrashPositions(trashGrid):
    positions = {}
    for row in range(len(trashGrid)):
        for col in range(len(trashGrid[row])):
            for indiv_piece in trashGrid[row][col]:

                positions[id(indiv_piece)] = (row, col)

    return positions

def tile_test(terrain_type, hours=168, pieces=100, seed=42):
    terrain = makeSoloTerrain(ROWS, COLS, terrain_type)
    trashGrid = trashpop(terrain, pieces, seed)
    initialPositions = getTrashPositions(trashGrid)
    randomizer = random.Random(seed + 1)

    weather = {
        "type": "sunny",
        "severity": "dry"
    }

    movedtrash = set()

    for hour in range(hours):
        before = getTrashPositions(trashGrid)
        trashGrid = moveTrash(trashGrid, terrain, weather, randomizer)
        after = getTrashPositions(trashGrid)
        for piece_num in before:
            if before[piece_num] != after[piece_num]:
                movedtrash.add(piece_num)

    finalPositions = getTrashPositions(trashGrid)
    total_move = 0

    for piece_num, start in initialPositions.items():
        finale = finalPositions[piece_num]
        distance = (
            abs(finale[0] - start[0]) +
            abs(finale[1] - start[1])
        )
        total_move += distance
    averageDistance = total_move / pieces

    return {
        "terrain": terrain_type,
        "initialTrash": pieces,
        "moved": len(movedtrash),
        "movementRate": len(movedtrash) / pieces * 100,
        "averageDistance": averageDistance
    }
    

def accredit():
    terrain_types = ("dry_sand", "wet_sand", "dirt", "water")
    le_results = []

    for terrain_type in terrain_types:
        print(f"\nTesting: {terrain_type}")
        result = tile_test(terrain_type)
        le_results.append(result)

        print(f"Initial trash: {result['initialTrash']}")
        print(f"Pieces moved: {result['moved']}")
        print(f"Movement rate: {result['movementRate']:.2f}%")
        print(f"Average displacement: {result['averageDistance']:.2f} tiles")

    print("\n========== FINAL RESULTS ==========")

    for result in le_results:

        print(
            f"{result['terrain']:12} | "
            f"Moved: {result['moved']:3} | "
            f"Movement: {result['movementRate']:.2f}% | "
            f"Distance: {result['averageDistance']:.2f}"
        )

    return le_results


if __name__ == "__main__":
    accredit()

