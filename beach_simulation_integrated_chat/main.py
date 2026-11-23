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

import cleaners
import combined_weather_markov
import initial_beach_grid
import People_trash
import tideMovement_updated
import trashInfo

# -------------------- USER-EDITABLE EXPERIMENT SETTINGS --------------------
SEED = 42
ROWS, COLS = 20, 36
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
# Weekly weather preference is set in combined_weather_markov.py (default 70%).
KEEP_DRY_SAND_ROWS = 1   # most-inland dry-sand rows that never flood (0 = no limit)
USE_HISTORICAL_WEATHER = True  # True downloads Open-Meteo records at runtime.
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

    # All FIVE trained Markov chains stay inside the weather module.
    combined_weather_markov.initialize_weather(
        seed=SEED, use_historical=USE_HISTORICAL_WEATHER)
    weekWeather = combined_weather_markov.next_weekly_weather()
    weeks = [weekWeather]
    current, severity = combined_weather_markov.next_hourly_weather()

    # Keep 2D trash as the sole owner of pieces. The optional 3D ocean grid is
    # intentionally disabled until depth-aware transport and cleanup exist.
    originalTerrain, trashGrid, _beachZones = initial_beach_grid.createInitialGrid(
        ROWS, COLS, condition="shoreline", seed=SEED, includeOcean=False)
    elevation = tideMovement_updated.create_elevation_grid(originalTerrain)
    tideCap = maxWaterLevel(originalTerrain, elevation)
    workers = createPeopleAndCleaners(originalTerrain, rng)
    details = makeWeatherDetails(current, severity, rng)
    terrain = originalTerrain
    created = 0
    frames = [snapshot(terrain, trashGrid, workers, 0, weekWeather, details, 0)]
    startingTrash = countTrash(trashGrid)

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
            tideLevel = tideMovement_updated.water_level(details)
            # MODEL LIMITATION: extreme illustrative surges can submerge the
            # entire finite grid, leaving nowhere for people to stand. Cap
            # inundation just below the most-inland row's minimum elevation,
            # preserving a narrow emergency dry strip instead of crashing.
            # This is a boundary assumption, not an observed tide constraint.
            tideLevel = min(tideLevel, tideCap)
            terrain = tideMovement_updated.update_tides_grid(
                originalTerrain, elevation, tideLevel)
                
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
    visualize(frames)
    return {"terrain": terrain, "trashGrid": trashGrid, "cleaners": workers,
            "frames": frames, "created": created, "removed": removed}


if __name__ == "__main__":
    main()
