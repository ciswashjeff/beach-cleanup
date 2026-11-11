"""Create a curved 2D beach with repeatable, fixed starting trash.

No classes, weather, movement, or cleanup. Keep this file next to
trashInfo2ndPass.py, which defines TrashInfo, Plastic, Glass, Free, Buried.
"""
import random
from trashInfo2ndPass import TrashInfo, Plastic, Glass, Free, Buried

# Six fixed trash groups for each starting condition.
# Each tuple: (horizontal_fraction, material, depth, quantity).
# Fractional positions make layouts work at different grid widths.
TRASH_GROUPS = [
    (0.08, Plastic, Free, 3),
    (0.24, Glass, Free, 2),
    (0.41, Plastic, Free, 4),
    (0.57, Glass, Buried, 2),
    (0.75, Plastic, Free, 3),
    (0.92, Glass, Free, 4),
]


def create_initial_grid(rows, cols, condition="shoreline", seed=42):
    """Return (terrain_grid, trash_grid, beach_grid).

    rows, cols: size of the entire connected region, including 3 beaches.
    condition: 'shoreline', 'ocean', or 'inland'.
    seed: fixes randomly generated mass/volume in TrashInfo.
    """
    if rows < 10 or cols < 9:
        raise ValueError("Use at least 10 rows and 9 columns")
    if condition not in ("shoreline", "ocean", "inland"):
        raise ValueError("condition must be 'shoreline', 'ocean', or 'inland'")

    # Band thicknesses scale with height of the grid.
    wet_width = max(1, round(rows * 0.15))
    dry_width = max(1, round(rows * 0.25))
    base = max(2, round(rows * 0.22))
    bend = max(1, round(rows * 0.15))

    # A simple smooth curved shoreline, with a deeper beach at the center.
    # The curve stretches to fit any number of columns.
    shoreline = []
    for c in range(cols):
        x = 2 * c / (cols - 1) - 1  # -1 on left, 0 center, +1 on right
        edge = base + round(bend * (1 - x * x))
        edge = min(edge, rows - wet_width - dry_width - 1)
        shoreline.append(edge)

    terrain_grid = []
    trash_grid = []
    beach_grid = []

    for r in range(rows):
        terrain_row = []
        trash_row = []
        beach_row = []

        for c in range(cols):
            edge = shoreline[c]
            if r < edge:
                terrain = "water"
            elif r < edge + wet_width:
                terrain = "wet_sand"
            elif r < edge + wet_width + dry_width:
                terrain = "dry_sand"
            else:
                terrain = "dirt"

            terrain_row.append(terrain)
            trash_row.append([])  # A stack of individual trash dictionaries
            beach_row.append(("left", "main", "right")[min(2, 3 * c // cols)])

        terrain_grid.append(terrain_row)
        trash_grid.append(trash_row)
        beach_grid.append(beach_row)

    # Each condition has predetermined locations, relative to the shoreline.
    # The seed keeps TrashInfo's random masses and volumes repeatable.
    previous_state = random.getstate()
    try:
        random.seed(seed)
        for position, material, depth, quantity in TRASH_GROUPS:
            c = round(position * (cols - 1))
            edge = shoreline[c]

            if condition == "ocean":
                r = max(0, edge - 1)
            elif condition == "shoreline":
                r = edge  # First row of wet sand
            else:  # inland: first row of dirt
                r = edge + wet_width + dry_width

            for _ in range(quantity):
                trash_grid[r][c].append(TrashInfo(material, depth))
    finally:
        random.setstate(previous_state)

    return terrain_grid, trash_grid, beach_grid


if __name__ == "__main__":
    terrain, trash, beaches = create_initial_grid(20, 36, condition="shoreline")
    symbols = {"water": "~", "wet_sand": ".", "dry_sand": ":", "dirt": "#"}
    print("Terrain (water ~, wet sand ., dry sand :, dirt #):")
    for row in terrain:
        print("".join(symbols[t] for t in row))
    print("\nTrash counts (dot = empty):")
    for row in trash:
        print("".join(str(len(tile)) if tile else "." for tile in row))
    print("\nTotal trash:", sum(len(tile) for row in trash for tile in row))
