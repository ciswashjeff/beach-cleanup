"""Simple weather-driven flooding for a curved 2D beach grid.

The original terrain grid stays unchanged; trash isn't moved.
Elevation values are an illustrative approximation, not measured heights.
"""

BASE_LEVEL = 1.1  # Baseline water level (feet)

# MODIFIED: fixed height of the top of the dry sand, in feet above MLLW (the
# same reference as BASE_LEVEL, which matches Virginia Key mean sea level).
# 5.4 ft is an ESTIMATE from Key Biscayne's ~3.4 ft NAVD88 ground elevation
# (+2.01 ft NAVD88-to-MLLW at NOAA station 8723214). Replace with surveyed
# Virginia Key dune-toe elevation (e.g., USGS lidar) when available.
SAND_TOP_LEVEL = 5.4

# MODIFIED: wind setup grows roughly with the SQUARE of wind speed (wind stress
# ~ speed^2), so light winds barely raise the water and storms dominate.
# Calibrated so a 68 km/h tropical-storm wind still gives 2.72 ft, the same
# as the old linear rule (68 * 0.04). Illustrative, not fitted to gauge data.
REFERENCE_WIND_KMH = 68
REFERENCE_WIND_SURGE_FT = 2.72
WIND_SURGE_COEFF = REFERENCE_WIND_SURGE_FT / REFERENCE_WIND_KMH ** 2  # ft/(km/h)^2

# MODIFIED: onshore winds push water up the beach; offshore winds pull it
# back (set-down). Other directions (E, W) have no effect.
ONSHORE_DIRECTIONS = ("N", "NE")
OFFSHORE_DIRECTIONS = ("S", "SW")
# ASSUMPTION, not measured: offshore set-down is half as strong as onshore
# setup at the same wind speed.
OFFSHORE_SETDOWN_FRACTION = 0.5
# The water never drops below Mean Lower Low Water (0 ft, the reference level).
MIN_WATER_LEVEL = 0.0

def wind_surge(weather):
    """Wind-driven water change in feet (wind speed in km/h).

    Positive for onshore winds (water rises), negative for offshore winds
    (water is pulled back), zero for other directions.
    """
    setup = WIND_SURGE_COEFF * weather["wind_speed"] ** 2
    if weather["wind_direction"] in ONSHORE_DIRECTIONS:
        return setup
    if weather["wind_direction"] in OFFSHORE_DIRECTIONS:
        return -OFFSHORE_SETDOWN_FRACTION * setup
    return 0.0


def pressure_surge(weather):
    """Simplified pressure contribution, in feet."""
    return (1013 - weather["pressure"]) * 0.033


def water_level(weather):
    """Calculate modeled level using hourly variables PASSED FROM main.py.

    Input dictionary from main.makeWeatherDetails():
        type: Markov-selected hourly weather type
        severity: Markov-selected hourly subtype (not used by tide formulas)
        wind_speed: randomly sampled from historical subtype range (km/h)
        pressure: randomly sampled from historical subtype range (hPa)
        wind_direction: meteorological direction, e.g. 'NE'

    The original behavior is intentionally preserved:
    - Windy: wind-driven setup/set-down
    - Tropical: wind-driven setup/set-down PLUS pressure effect
    - Rainy and sunny: baseline level only
    These formulas are an illustrative surge model, not astronomical tides.
    """
    # All four physical variables come from main for every hourly update.
    # Validate their presence so the interface fails clearly if main changes.
    for key in ("type", "wind_speed", "wind_direction", "pressure"):
        if key not in weather:
            raise KeyError(f"Missing hourly weather variable: {key}")

    level = BASE_LEVEL
    if weather["type"] == "windy":
        level += wind_surge(weather)
    # MODIFIED: the supplied weather Markov module uses "tropical", not
    # "tropical storm". Accept both names for backwards compatibility.
    elif weather["type"] in ("tropical", "tropical storm"):
        level += wind_surge(weather) + pressure_surge(weather)
    # MODIFIED: offshore set-down can lower the water, but not below MLLW.
    return max(level, MIN_WATER_LEVEL)


def create_elevation_grid(terrain, sand_top=SAND_TOP_LEVEL, slope=None):
    """Create per-tile elevations using each column's curved water edge.

    Rows increase inland. MODIFIED: by default the beach has a FIXED height:
    the most-inland sand row in every column sits at ``sand_top`` feet, and
    the rise from BASE_LEVEL is split evenly over that column's sand rows.
    Changing the grid size then changes only the detail, not the beach's
    height. The same per-row step continues into the water and dirt rows.
    Passing ``slope`` (feet per row) restores the old fixed-step behavior.
    """
    if not terrain or not terrain[0]:
        raise ValueError("terrain must be a nonempty rectangular 2D grid")
    rows = len(terrain)
    cols = len(terrain[0])
    if any(len(row) != cols for row in terrain):
        raise ValueError("terrain must be rectangular")
    if slope is not None and slope <= 0:
        raise ValueError("slope must be positive")
    if slope is None and sand_top <= BASE_LEVEL:
        raise ValueError("sand_top must be above BASE_LEVEL")

    elevation = [[0.0 for _ in range(cols)] for _ in range(rows)]
    for c in range(cols):
        shoreline = next((r for r in range(rows)
                          if terrain[r][c] != "water"), rows)
        if slope is None:
            sand_rows = sum(terrain[r][c] in ("wet_sand", "dry_sand")
                            for r in range(rows))
            if sand_rows == 0:
                raise ValueError(f"column {c} has no sand rows")
            step = (sand_top - BASE_LEVEL) / sand_rows
        else:
            step = slope
        for r in range(rows):
            elevation[r][c] = BASE_LEVEL + (r - shoreline + 1) * step
    return elevation


def update_tides_grid(original_terrain, elevation, level):
    """Return a NEW terrain grid for this water level; the original is unchanged.

    Any tile at or below the water level is water. MODIFIED: when the water
    drops below normal (offshore wind), original water tiles that end up
    above the water level are uncovered and shown as wet sand.
    This only changes terrain classification. Trash remains untouched.
    """
    if len(original_terrain) != len(elevation) or any(
        len(terrain_row) != len(elevation_row)
        for terrain_row, elevation_row in zip(original_terrain, elevation)
    ):
        raise ValueError("terrain and elevation must have matching dimensions")

    def tile(r, c):
        if elevation[r][c] <= level:
            return "water"
        if original_terrain[r][c] == "water":
            return "wet_sand"  # Uncovered seabed.
        return original_terrain[r][c]

    return [[tile(r, c) for c in range(len(original_terrain[r]))]
            for r in range(len(original_terrain))]


def show_tide_demo(terrain, before, flooded, recovered, save_path=None):
    """Visualize shoreline flooding and recession (requires matplotlib)."""
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap, BoundaryNorm
    from matplotlib.patches import Patch

    types = ("water", "wet_sand", "dry_sand", "dirt")
    colors = ("#66b7db", "#d8b57a", "#f4dcaa", "#86a86f")
    cmap = ListedColormap(colors)
    norm = BoundaryNorm([-.5, .5, 1.5, 2.5, 3.5], cmap.N)

    fig, axes = plt.subplots(1, 3, figsize=(15, 5), layout="constrained")
    for ax, label, grid in zip(
        axes,
        ("Original beach", "Higher water level", "Water receded"),
        (before, flooded, recovered),
    ):
        image = [[types.index(tile) for tile in row] for row in grid]
        ax.imshow(image, cmap=cmap, norm=norm, interpolation="nearest")
        ax.set_title(label)
        ax.set_xlabel("Column")
        ax.set_ylabel("Row")
        ax.set_aspect("equal")

    fig.legend(
        handles=[Patch(color=color, label=name.replace("_", " ").title())
                 for name, color in zip(types, colors)],
        loc="outside lower center", ncol=4,
    )
    if save_path:
        fig.savefig(save_path, dpi=160, bbox_inches="tight")
    plt.show()
    return fig


if __name__ == "__main__":
    # Run this file directly to see the tides affect the curved beach.
    from initial_beach_grid import create_initial_grid

    terrain, trash, beaches = create_initial_grid(
        rows=20, cols=36, condition="shoreline", seed=42
    )
    elevation = create_elevation_grid(terrain)

    # Baseline -> wind-driven flooding -> baseline again.
    baseline_level = BASE_LEVEL
    windy_weather = {
        "type": "windy", "wind_speed": 49,
        "wind_direction": "NE", "pressure": 1010,
    }
    raised_level = water_level(windy_weather)

    before = update_tides_grid(terrain, elevation, baseline_level)
    flooded = update_tides_grid(terrain, elevation, raised_level)
    recovered = update_tides_grid(terrain, elevation, baseline_level)

    count_water = lambda grid: sum(tile == "water" for row in grid for tile in row)
    print(f"Baseline water level: {baseline_level:.2f} ft")
    print(f"Windy water level:    {raised_level:.2f} ft")
    print(f"Water tiles: {count_water(before)} -> {count_water(flooded)} "
          f"-> {count_water(recovered)}")
    print(f"Original terrain unchanged: {terrain == recovered}")
    print(f"Total trash unchanged: {sum(len(tile) for row in trash for tile in row)}")

    show_tide_demo(terrain, before, flooded, recovered,
                   save_path="tide_demo.png")
