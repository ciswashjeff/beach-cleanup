"""Simple weather-driven flooding for a curved 2D beach grid.

The original terrain grid stays unchanged; trash isn't moved.
Elevation values are an illustrative approximation, not measured heights.
"""

BASE_LEVEL = 1.1  # Baseline water level (feet)

# MODIFIED: wind setup grows roughly with the SQUARE of wind speed (wind stress
# ~ speed^2), so light winds barely raise the water and storms dominate.
# Calibrated so a 68 km/h tropical-storm wind still gives 2.72 ft, the same
# as the old linear rule (68 * 0.04). Illustrative, not fitted to gauge data.
REFERENCE_WIND_KMH = 68
REFERENCE_WIND_SURGE_FT = 2.72
WIND_SURGE_COEFF = REFERENCE_WIND_SURGE_FT / REFERENCE_WIND_KMH ** 2  # ft/(km/h)^2

def wind_surge(weather):
    """Simplified wind-driven water rise, in feet."""
    if weather["wind_direction"] in ("N", "NE"):
        return WIND_SURGE_COEFF * weather["wind_speed"] ** 2
    return 0.0


def pressure_surge(weather):
    """Simplified pressure contribution, in feet."""
    return (1013 - weather["pressure"]) * 0.033


def water_level(weather):
    """Calculate modeled water level from the weather dictionary."""
    level = BASE_LEVEL
    if weather["type"] == "windy":
        level += wind_surge(weather)
    # MODIFIED: the supplied weather Markov module uses "tropical", not
    # "tropical storm". Accept both names for backwards compatibility.
    elif weather["type"] in ("tropical", "tropical storm"):
        level += wind_surge(weather) + pressure_surge(weather)
    return level


def create_elevation_grid(terrain, slope=0.2):
    """Create per-tile elevations using each column's curved water edge.

    Rows increase inland, and each row inland adds ``slope`` feet.
    """
    if not terrain or not terrain[0]:
        raise ValueError("terrain must be a nonempty rectangular 2D grid")
    rows = len(terrain)
    cols = len(terrain[0])
    if any(len(row) != cols for row in terrain):
        raise ValueError("terrain must be rectangular")
    if slope <= 0:
        raise ValueError("slope must be positive")

    elevation = [[0.0 for _ in range(cols)] for _ in range(rows)]
    for c in range(cols):
        shoreline = next((r for r in range(rows)
                          if terrain[r][c] != "water"), rows)
        for r in range(rows):
            elevation[r][c] = BASE_LEVEL + (r - shoreline + 1) * slope
    return elevation


def update_tides_grid(original_terrain, elevation, level):
    """Return a NEW flooded terrain grid without changing the original.

    This only changes terrain classification. Trash remains untouched.
    """
    if len(original_terrain) != len(elevation) or any(
        len(terrain_row) != len(elevation_row)
        for terrain_row, elevation_row in zip(original_terrain, elevation)
    ):
        raise ValueError("terrain and elevation must have matching dimensions")

    return [
        ["water" if elevation[r][c] <= level else original_terrain[r][c]
         for c in range(len(original_terrain[r]))]
        for r in range(len(original_terrain))
    ]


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
        "type": "windy", "wind_speed": 25,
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
