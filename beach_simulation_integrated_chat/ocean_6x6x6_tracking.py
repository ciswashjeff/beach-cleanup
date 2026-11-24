"""6 x 6 x 4 ocean-only trash movement experiment.

Run alongside initial_beach_grid.py, trashInfo.py, oceanMovement.py,
and tideMovement.py. Existing functions create the ocean and trash objects
and move the trash. This script sets initial occupancy, applies a repeating
tide, records positions, and plots one subplot per ocean depth layer.
"""

import math
import random
import matplotlib.pyplot as plt

import initial_beach_grid
import oceanMovement
import tideMovement
import trashInfo


# -------------------- EXPERIMENT SETTINGS --------------------
SIZE = 6                 # Ocean width and length: 6 x 6.
DEPTH_LEVELS = 4         # Ocean depth: 4 layers (0 through 3).
HOURS = 48               # One call to the existing ocean mover per hour.
SEED = 42                # Repeatable starting cells and movement RNG.
OCCUPIED_FRACTION = 0.20 # One initial piece per selected valid water cell.
LOCKED_DEPTH = 2         # Preserve the original movement depth restriction.

# Repeat the same tide cycle every 12 hours, without changing the weather.
# The level varies smoothly between baseline +/- TIDE_AMPLITUDE feet.
TIDE_PERIOD_HOURS = 12
TIDE_AMPLITUDE = 0.5    # Feet; change to adjust strength of tide fluctuations.

# Keep weather, wind speed, wind direction, and pressure constant throughout.
WEATHER = {
    "type": "windy",
    "severity": "medium",
    "wind_speed": 20.0,     # km/h
    "pressure": 1016.0,    # hPa
    "wind_direction": "E",
}


def snapshot_ocean(ocean_grid):
    """Record each piece's (column, row, depth) without modifying the grid."""
    locations = {}
    for depth, layer in enumerate(ocean_grid):
        for row, line in enumerate(layer):
            for column, cell in enumerate(line):
                # None denotes a coordinate outside the modeled water volume.
                if cell is not None:
                    for piece in cell:
                        locations[id(piece)] = (column, row, depth)
    return locations


def show_results(snapshots):
    """Show one stacked subplot per layer, with trash piece counts over time."""
    # Snapshot 0 is the initial state; following snapshots are hourly states.
    hours = list(range(len(snapshots)))

    # Derive plot-only counts from the existing recorded positions.
    # Each row indexes a depth layer; each column indexes a simulation hour.
    layer_counts = [[0] * len(snapshots) for _ in range(DEPTH_LEVELS)]
    for hour, positions in enumerate(snapshots):
        for _column, _row, depth in positions.values():
            layer_counts[depth][hour] += 1

    # Four subplots share the same hour axis for easy comparison.
    fig, axs = plt.subplots(
        DEPTH_LEVELS, 1, figsize=(12, 11), sharex=True,
        constrained_layout=True
    )
    fig.suptitle("Trash Distribution Across Ocean Layers Over Time")

    # Keep the vertical scale the same in all panels so their counts are comparable.
    maximum_count = max(max(counts) for counts in layer_counts)
    for depth, ax in enumerate(axs):
        ax.plot(hours, layer_counts[depth], linewidth=2)
        ax.set_title(f"Layer {depth}" + (" (surface)" if depth == 0 else ""))
        ax.set_ylabel("Trash pieces")
        ax.set_ylim(0, max(1, maximum_count) + 1)
        ax.set_xlim(0, HOURS)
        ax.grid(True, alpha=0.25)

    axs[-1].set_xlabel("Simulation timestep (hours)")
    plt.show()


def main():
    # Create only an ocean surface. The existing function creates its 3D volume.
    terrain = [["water" for _ in range(SIZE)] for _ in range(SIZE)]
    ocean_grid = initial_beach_grid.createOceanGrid(
        terrain, depthLevels=DEPTH_LEVELS, seed=SEED
    )

    # Find valid ocean cells in all four layers; clear the generator's fixed
    # initial trash groups before placing pieces for this controlled experiment.
    valid_cells = [
        (depth, row, column)
        for depth, layer in enumerate(ocean_grid)
        for row, line in enumerate(layer)
        for column, cell in enumerate(line)
        if cell is not None
    ]
    for depth, row, column in valid_cells:
        ocean_grid[depth][row][column].clear()

    # Occupy about 20% of ALL valid 3D ocean cells, with every piece starting
    # at the surface (depth 0). There is one piece in each selected surface cell.
    placement_rng = random.Random(SEED)
    occupied_count = round(OCCUPIED_FRACTION * len(valid_cells))
    surface_cells = [cell for cell in valid_cells if cell[0] == 0]
    if occupied_count > len(surface_cells):
        raise ValueError("20% of valid ocean cells exceeds available surface cells")
    occupied_cells = placement_rng.sample(surface_cells, occupied_count)
    for depth, row, column in occupied_cells:
        material = placement_rng.choice((trashInfo.plastic, trashInfo.glass))
        ocean_grid[depth][row][column].append(
            trashInfo.trashInfo(material, trashInfo.free)
        )

    # The existing ocean mover expects a separate 2D trash grid as an interface.
    # This is a transfer buffer, not a second beach or another movement model.
    surface_trash = [[[] for _ in range(SIZE)] for _ in range(SIZE)]

    # Use the original tide function ONCE to establish a fixed baseline.
    # All subsequent variation is a smooth, repeating sinusoidal tide.
    baseline_tide = tideMovement.water_level(WEATHER)
    previous_tide_level = baseline_tide
    movement_rng = random.Random(SEED + 2)

    # Capture initial positions before any movement; all pieces are in Layer 0.
    snapshots = [snapshot_ocean(ocean_grid)]

    for hour in range(1, HOURS + 1):
        # The sine wave rises, falls, and repeats every TIDE_PERIOD_HOURS hours.
        # Since the weather is fixed, only the tide changes between hours.
        tide_level = baseline_tide + TIDE_AMPLITUDE * math.sin(
            2 * math.pi * hour / TIDE_PERIOD_HOURS
        )

        # Reuse the existing ocean movement function; no new movement rules.
        # It receives both current and preceding water levels to detect changes.
        ocean_grid, _stranded_mass = oceanMovement.moveOceanTrash(
            ocean_grid, surface_trash, terrain, WEATHER,
            tide_level, previous_tide_level, movement_rng,
            lockedDepth=LOCKED_DEPTH
        )

        # Advance the baseline for the next call and record this hour's positions.
        previous_tide_level = tide_level
        snapshots.append(snapshot_ocean(ocean_grid))

    print(f"Ocean dimensions: {SIZE} x {SIZE} x {DEPTH_LEVELS}")
    print(f"Valid ocean cells: {len(valid_cells)}")
    print(f"Initially occupied: {occupied_count} "
          f"({100 * occupied_count / len(valid_cells):.1f}% of valid cells)")
    print(f"Final trash in 3D ocean: {len(snapshots[-1])} pieces")
    print(f"Tide baseline: {baseline_tide:.3f} ft; "
          f"amplitude: +/-{TIDE_AMPLITUDE:.3f} ft; "
          f"period: {TIDE_PERIOD_HOURS} hours")

    # Plot only the four layer-count time series; no other graphs are displayed.
    show_results(snapshots)


if __name__ == "__main__":
    main()
