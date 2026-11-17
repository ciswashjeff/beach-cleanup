"""Create the curved 2D beach and an optional, layered 3D ocean.

The original terrain/trash/beach grids use [row][col].
The additional ocean grid uses [depth][row][col], where depth 0 is the
surface and deeper numbers move toward the seabed. Ocean cells contain lists
of individual trash dictionaries; None means land or below the seabed.

This module only sets starting conditions: it does NOT move trash.
Requires the supplied trashInfo.py in the same directory.
"""

import random
from trashInfo import trashInfo, plastic, glass, free, buried


# Six fixed groups for the original beach starting condition.
# (horizontal fraction, material, free/buried state, quantity)
trashGroups = [
    (0.08, plastic, free, 3),
    (0.24, glass, free, 2),
    (0.41, plastic, free, 4),
    (0.57, glass, buried, 2),
    (0.75, plastic, free, 3),
    (0.92, glass, free, 4),
]

# Fixed groups of trash starting in the ocean (18 items total).
# (column fraction, distance offshore fraction, depth fraction,
#  material, free/buried state, quantity)
# 0.0 offshore = next to shoreline; 1.0 = outermost ocean row.
# 0.0 depth = water surface; 1.0 = deepest AVAILABLE layer at that cell.
oceanTrashGroups = [
    (0.08, 0.10, 0.00, plastic, free, 3),
    (0.24, 0.50, 0.50, glass, free, 2),
    (0.41, 0.85, 1.00, plastic, free, 4),
    (0.57, 1.00, 1.00, glass, free, 2),
    (0.75, 0.65, 0.50, plastic, free, 3),
    (0.92, 1.00, 1.00, glass, free, 4),
]


def createOceanGrid(terrainGrid, depthLevels=4, seed=42):
    """Build a 3D ocean grid aligned with the existing 2D terrain grid.

    oceanGrid[depth][row][col] is:
      []       water at this depth, initially without trash
      [dict]   water at this depth, containing one or more trash pieces
      None     land, or a depth below the seabed at this (row, col)

    Depth 0 represents the surface. Increasing depth numbers are deeper.
    Water is shallow by the shore and grows deeper farther offshore;
    the bottom profile is illustrative, not measured bathymetry.
    """
    if not terrainGrid or not terrainGrid[0]:
        raise ValueError("terrainGrid must be a nonempty 2D grid")
    if not isinstance(depthLevels, int) or depthLevels < 1:
        raise ValueError("depthLevels must be a positive integer")

    rows, cols = len(terrainGrid), len(terrainGrid[0])
    if any(len(row) != cols for row in terrainGrid):
        raise ValueError("terrainGrid must be rectangular")

    # The first land row in a column is its shoreline.
    shoreline = [
        next((r for r in range(rows) if terrainGrid[r][c] != "water"), rows)
        for c in range(cols)
    ]

    oceanGrid = [
        [[None for _ in range(cols)] for _ in range(rows)]
        for _ in range(depthLevels)
    ]

    # Fill only physically available layers. Cells near the shore have one
    # shallow layer; cells far offshore may have all depthLevels layers.
    for c, edge in enumerate(shoreline):
        for r in range(edge):
            if terrainGrid[r][c] != "water":
                continue
            distanceOffshore = edge - 1 - r
            maxDistance = max(1, edge - 1)
            availableLayers = 1 + round(
                (distanceOffshore / maxDistance) * (depthLevels - 1)
            )
            for depth in range(availableLayers):
                oceanGrid[depth][r][c] = []

    # Set a reproducible initial trash arrangement at DIFFERENT depths.
    # Save/restore random state to avoid affecting other simulation modules.
    previousState = random.getstate()
    try:
        random.seed(seed)
        for (columnFraction, offshoreFraction, depthFraction,
             material, trashState, quantity) in oceanTrashGroups:
            c = round(columnFraction * (cols - 1))
            edge = shoreline[c]
            if edge == 0:
                raise ValueError("Ocean trash cannot be placed: no water in column")
            r = edge - 1 - round(offshoreFraction * (edge - 1))

            availableDepths = [
                depth for depth in range(depthLevels)
                if oceanGrid[depth][r][c] is not None
            ]
            depth = round(depthFraction * (len(availableDepths) - 1))

            for _ in range(quantity):
                oceanGrid[depth][r][c].append(trashInfo(material, trashState))
    finally:
        random.setstate(previousState)

    return oceanGrid


def createInitialGrid(rows, cols, condition="shoreline", seed=42,
                      includeOcean=False, depthLevels=4):
    """Create beach setup; optionally also return the 3D ocean grid.

    Default, backward-compatible return:
        terrainGrid, trashGrid, beachGrid

    When includeOcean=True:
        terrainGrid, trashGrid, beachGrid, oceanGrid

    condition 'shoreline' and 'inland' keep the original 18 beach trash
    pieces. condition 'ocean' with includeOcean=True puts its initial trash
    only in oceanGrid, instead of duplicating it in the 2D trash grid.
    The separate ocean starting trash is always the same for a given seed.
    """
    if rows < 10 or cols < 9:
        raise ValueError("Use at least 10 rows and 9 columns")
    if condition not in ("shoreline", "ocean", "inland"):
        raise ValueError("condition must be 'shoreline', 'ocean', or 'inland'")

    wetWidth = max(1, round(rows * 0.15))
    dryWidth = max(1, round(rows * 0.25))
    base = max(2, round(rows * 0.22))
    bend = max(1, round(rows * 0.15))

    shoreline = []
    for c in range(cols):
        x = 2 * c / (cols - 1) - 1
        edge = base + round(bend * (1 - x * x))
        edge = min(edge, rows - wetWidth - dryWidth - 1)
        shoreline.append(edge)

    terrainGrid, trashGrid, beachGrid = [], [], []
    for r in range(rows):
        terrainRow, trashRow, beachRow = [], [], []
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
            trashRow.append([])
            beachRow.append(("left", "main", "right")[min(2, 3 * c // cols)])
        terrainGrid.append(terrainRow)
        trashGrid.append(trashRow)
        beachGrid.append(beachRow)

    # Keep the original beach trash in its original positions.
    # In the 3D 'ocean' condition, the ocean layer owns that starting trash.
    if not (includeOcean and condition == "ocean"):
        previousState = random.getstate()
        try:
            random.seed(seed)
            for position, material, state, quantity in trashGroups:
                c = round(position * (cols - 1))
                edge = shoreline[c]
                if condition == "ocean":
                    r = max(0, edge - 1)
                elif condition == "shoreline":
                    r = edge
                else:
                    r = edge + wetWidth + dryWidth
                for _ in range(quantity):
                    trashGrid[r][c].append(trashInfo(material, state))
        finally:
            random.setstate(previousState)

    if includeOcean:
        # Independent seed, so ocean trash does not depend on the 2D groups.
        oceanGrid = createOceanGrid(terrainGrid, depthLevels, seed=seed + 1)
        return terrainGrid, trashGrid, beachGrid, oceanGrid
    return terrainGrid, trashGrid, beachGrid


# Optional snake_case aliases for other project files, including tideMovement.
create_initial_grid = createInitialGrid
create_ocean_grid = createOceanGrid


if __name__ == "__main__":
    terrain, trash, beaches, ocean = createInitialGrid(
        20, 36, condition="shoreline", seed=42,
        includeOcean=True, depthLevels=4
    )

    print("BEACH TERRAIN (~ water, . wet sand, : dry sand, # dirt):")
    symbols = {"water": "~", "wet_sand": ".", "dry_sand": ":", "dirt": "#"}
    for row in terrain:
        print("".join(symbols[t] for t in row))

    print("\n2D beach trash:", sum(len(cell) for row in trash for cell in row))

    for depth, layer in enumerate(ocean):
        print(f"\nOCEAN DEPTH {depth} (0 is the surface):")
        for row in layer:
            # blank = not a water cell at this depth, ~ = empty water,
            # digits = number of trash pieces at this location/depth.
            print("".join(" " if cell is None else
                          "~" if not cell else str(min(9, len(cell)))
                          for cell in row))
        print("Trash at depth", depth, ":",
              sum(len(cell) for row in layer for cell in row if cell is not None))
