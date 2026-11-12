"""Create a curved 2D beach with repeatable, fixed starting trash.

No classes, weather, movement, or cleanup. Keep this file next to
trashInfo2ndPass.py, which defines TrashInfo, Plastic, Glass, Free, Buried.
"""
import random
from trashInfo2ndPass import TrashInfo, Plastic, Glass, Free, Buried

# Six fixed trash groups for each starting condition.
# Each tuple: (horizontalFraction, material, depth, quantity).
# Fractional positions make layouts work at different grid widths.
trashGroups = [
    (0.08, Plastic, Free, 3),
    (0.24, Glass, Free, 2),
    (0.41, Plastic, Free, 4),
    (0.57, Glass, Buried, 2),
    (0.75, Plastic, Free, 3),
    (0.92, Glass, Free, 4),
]


def createInitialGrid(rows, cols, condition="shoreline", seed=42):
    """Return (terrainGrid, trashGrid, beachGrid).

    rows, cols: size of the entire connected region, including 3 beaches.
    condition: 'shoreline', 'ocean', or 'inland'.
    seed: fixes randomly generated mass/volume in TrashInfo.
    """
    if rows < 10 or cols < 9:
        raise ValueError("Use at least 10 rows and 9 columns")
    if condition not in ("shoreline", "ocean", "inland"):
        raise ValueError("condition must be 'shoreline', 'ocean', or 'inland'")

    # Band thicknesses scale with height of the grid.
    wetWidth = max(1, round(rows * 0.15))
    dryWidth = max(1, round(rows * 0.25))
    base = max(2, round(rows * 0.22))
    bend = max(1, round(rows * 0.15))

    # A simple smooth curved shoreline, with a deeper beach at the center.
    # The curve stretches to fit any number of columns.
    shoreline = []
    for c in range(cols):
        x = 2 * c / (cols - 1) - 1  # -1 on left, 0 center, +1 on right
        edge = base + round(bend * (1 - x * x))
        edge = min(edge, rows - wetWidth - dryWidth - 1)
        shoreline.append(edge)

    terrainGrid = []
    trashGrid = []
    beachGrid = []

    for r in range(rows):
        terrainRow = []
        trashRow = []
        beachRow = []

        for c in range(cols):
            edge = shoreline[c]
            if r < edge:
                terrain = "water"
            elif r < edge + wetWidth:
                terrain = "wet_sand"
            elif r < edge + wetWidth + dryWidth:
                terrain = "dry_sand"
            else:
                terrain = "dirt"

            terrainRow.append(terrain)
            trashRow.append([])  # A stack of individual trash dictionaries
            beachRow.append(("left", "main", "right")[min(2, 3 * c // cols)])

        terrainGrid.append(terrainRow)
        trashGrid.append(trashRow)
        beachGrid.append(beachRow)

    # Each condition has predetermined locations, relative to the shoreline.
    # The seed keeps TrashInfo's random masses and volumes repeatable.
    previousState = random.getstate()
    try:
        random.seed(seed)
        for position, material, depth, quantity in trashGroups:
            c = round(position * (cols - 1))
            edge = shoreline[c]

            if condition == "ocean":
                r = max(0, edge - 1)
            elif condition == "shoreline":
                r = edge  # First row of wet sand
            else:  # inland: first row of dirt
                r = edge + wetWidth + dryWidth

            for _ in range(quantity):
                trashGrid[r][c].append(TrashInfo(material, depth))
    finally:
        random.setstate(previousState)

    return terrainGrid, trashGrid, beachGrid


if __name__ == "__main__":
    terrain, trash, beaches = createInitialGrid(20, 36, condition="shoreline")
    symbols = {"water": "~", "wet_sand": ".", "dry_sand": ":", "dirt": "#"}
    print("Terrain (water ~, wet sand ., dry sand :, dirt #):")
    for row in terrain:
        print("".join(symbols[t] for t in row))
    print("\nTrash counts (dot = empty):")
    for row in trash:
        print("".join(str(len(tile)) if tile else "." for tile in row))
    print("\nTotal trash:", sum(len(tile) for row in trash for tile in row))
