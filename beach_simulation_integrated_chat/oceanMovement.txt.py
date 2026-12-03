"""Hourly 3D ocean transport. Probabilities are adjustable model assumptions."""

import tideMovement


# ADDED: Representative seawater density in g/cm^3.
SEAWATER_DENSITY = 1.025

# ADDED: Adjustable relative choice weight, not a
# measured rise/sink speed.
BUOYANCY_WEIGHT = 10.0

# ADDED: Treat numerical rounding near neutral
# density as neutral.
DENSITY_TOLERANCE = 1e-9


def countOceanTrash(oceanGrid):
    return sum(
        piece['mass']
        for layer in oceanGrid
        for row in layer
        for cell in row
        if cell is not None
        for piece in cell
    )


def moveOceanTrash(oceanGrid, trashGrid, terrain, weather,
                   tideLevel, previousTideLevel, rng,
                   lockedDepth=2):

    """Return a new ocean grid and mass transferred to the 2D beach grid.

    Depth 0 is surface. Density controls vertical motion at every depth.
    MODIFIED: lockedDepth is accepted only for caller compatibility.
    One piece moves at most one tile per update. Tide change is a proxy for
    current, not a measured current velocity. Wind acts only at the surface.
    The original ocean geometry stays fixed; exposed surface cells strand trash.
    """

    # MODIFIED: No depth lock or validation of the
    # obsolete lock is needed.
    # This also permits single-layer oceans with
    # the default argument.

    rows, cols = len(terrain), len(terrain[0])

    result = [
        [
            [None if cell is None else [] for cell in row]
            for row in layer
        ]
        for layer in oceanGrid
    ]

    tideChange = tideLevel - previousTideLevel
    tideStrength = min(1.0, abs(tideChange) / 0.5)

    tideDirection = (
        1 if tideChange > 0
        else -1 if tideChange < 0
        else 0
    )

    windStrength = min(
        1.0,
        max(0.0, weather['wind_speed']) / 35.0
    )

    direction = weather['wind_direction']

    # Match tideMovement's onshore/offshore conventions.
    # E/W move alongshore.
    windRow = (
        1 if direction in tideMovement.ONSHORE_DIRECTIONS
        else -1 if direction in tideMovement.OFFSHORE_DIRECTIONS
        else 0
    )

    windCol = (
        1 if direction in ('E', 'NE')
        else -1 if direction in ('W', 'SW')
        else 0
    )

    transferred = 0.0

    for depth, layer in enumerate(oceanGrid):
        for row, line in enumerate(layer):
            for col, cell in enumerate(line):

                if not cell:
                    continue

                for piece in cell:

                    # Only surface litter can strand
                    # as water recedes.
                    if depth == 0 and terrain[row][col] != 'water':

                        trashGrid[row][col].append(piece)
                        transferred += piece['mass']
                        continue

                    choices = [(depth, row, col, False)]
                    weights = [1.0]

                    def offer(d, r, c, weight):

                        if weight <= 0 or not (
                            0 <= d < len(result)
                            and 0 <= r < rows
                            and 0 <= c < cols
                        ):
                            return

                        # Surface trash reaching land or
                        # the flooded beach beyond the
                        # fixed ocean geometry enters
                        # the 2D grid.
                        beach = depth == 0 and d == 0 and (
                            terrain[r][c] != 'water'
                            or result[d][r][c] is None
                        )

                        if beach or (
                            result[d][r][c] is not None
                            and terrain[r][c] == 'water'
                        ):

                            choices.append((d, r, c, beach))
                            weights.append(weight)

                    # Tide pushes all depths horizontally.
                    # Wind adds surface drift.
                    for dr, dc in (
                        (1, 0), (-1, 0),
                        (0, 1), (0, -1)
                    ):

                        weight = tideStrength * (
                            1.0 if dr == tideDirection
                            else 0.15 if dc
                            else 0.05
                        )

                        if depth == 0:

                            weight += windStrength * max(
                                0,
                                dr * windRow + dc * windCol
                            )

                        offer(
                            depth,
                            row + dr,
                            col + dc,
                            weight
                        )

                    # ==========================================
                    # MODIFIED: DENSITY-DEPENDENT BUOYANCY
                    # ==========================================

                    # MODIFIED: Use actual density (g/cm^3),
                    # not the old material-specific
                    # "buoyancy" probability multiplier.
                    density = piece['density']

                    # ADDED: Signed relative density difference
                    # approximates the direction and relative
                    # strength of net buoyant force.
                    buoyancy = (
                        SEAWATER_DENSITY - density
                    ) / SEAWATER_DENSITY

                    # ADDED: Convert the magnitude of the
                    # density difference into a movement weight.
                    verticalWeight = (
                        BUOYANCY_WEIGHT * abs(buoyancy)
                    )

                    # MODIFIED: Positive buoyancy allows rising
                    # at ANY depth, even when the tide is
                    # constant or falling.
                    if density < (
                        SEAWATER_DENSITY - DENSITY_TOLERANCE
                    ):

                        offer(
                            depth - 1,
                            row,
                            col,
                            verticalWeight
                        )

                    # MODIFIED: Dense pieces sink even
                    # during a rising tide.
                    elif density > (
                        SEAWATER_DENSITY + DENSITY_TOLERANCE
                    ):

                        offer(
                            depth + 1,
                            row,
                            col,
                            verticalWeight
                        )

                    # ADDED: Neutral pieces have no
                    # density-driven vertical choice.
                    # offer() rejects out-of-bounds
                    # and solid cells.

                    # ==========================================
                    # END MODIFIED BUOYANCY SECTION
                    # ==========================================

                    d, r, c, beach = rng.choices(
                        choices,
                        weights=weights,
                        k=1
                    )[0]

                    if beach:

                        trashGrid[r][c].append(piece)
                        transferred += piece['mass']

                    else:

                        result[d][r][c].append(piece)

    return result, transferred