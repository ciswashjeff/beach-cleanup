"""Hourly 3D ocean transport. Probabilities are adjustable model assumptions."""
import math
import tideMovement


def windVector(direction):
    """Meteorological FROM direction to downwind (row, column) unit vector.

    Grid top is north, rows increase south/inland, columns east/right.
    """
    vectors = {"N": (1, 0), "NE": (1, -1), "E": (0, -1),
               "SE": (-1, -1), "S": (-1, 0), "SW": (-1, 1),
               "W": (0, 1), "NW": (1, 1)}
    dr, dc = vectors.get(str(direction).strip().upper(), (0, 0))
    length = math.hypot(dr, dc)
    return (dr / length, dc / length) if length else (0.0, 0.0)


def countOceanTrash(oceanGrid):
    return sum(piece['mass'] for layer in oceanGrid for row in layer
               for cell in row if cell is not None for piece in cell)


def moveOceanTrash(oceanGrid, trashGrid, terrain, weather, tideLevel,
                   previousTideLevel, rng, lockedDepth=2):
    """Return a new ocean grid and mass transferred to the 2D beach grid.

    Depth 0 is surface. At lockedDepth or deeper, upward moves are forbidden.
    One piece moves at most one tile per update. Tide change is a proxy for
    current, not a measured current velocity. Wind acts only at the surface.
    The original ocean geometry stays fixed; exposed surface cells strand trash.
    """
    if not 1 <= lockedDepth <= len(oceanGrid):
        raise ValueError('lockedDepth must be between 1 and the number of layers')
    rows, cols = len(terrain), len(terrain[0])
    result = [[[None if cell is None else [] for cell in row]
               for row in layer] for layer in oceanGrid]
    tideChange = tideLevel - previousTideLevel
    tideStrength = min(1.0, abs(tideChange) / 0.5)
    tideDirection = 1 if tideChange > 0 else -1 if tideChange < 0 else 0
    windStrength = min(1.0, max(0.0, weather['wind_speed']) / 35.0)
    direction = weather['wind_direction']
    # ADDED WIND: share the same downwind vector with beach transport.
    windRow, windCol = windVector(direction)
    transferred = 0.0
    for depth, layer in enumerate(oceanGrid):
        for row, line in enumerate(layer):
            for col, cell in enumerate(line):
                if not cell:
                    continue
                for piece in cell:
                    # Only surface litter can strand as water recedes.
                    if depth == 0 and terrain[row][col] != 'water':
                        trashGrid[row][col].append(piece)
                        transferred += piece['mass']
                        continue
                    choices = [(depth, row, col, False)]
                    weights = [1.0]
                    def offer(d, r, c, weight):
                        if weight <= 0 or not (0 <= d < len(result) and
                                               0 <= r < rows and 0 <= c < cols):
                            return
                        # Surface trash reaching land or the flooded beach
                        # beyond the fixed ocean geometry enters the 2D grid.
                        beach = depth == 0 and d == 0 and (
                            terrain[r][c] != 'water' or result[d][r][c] is None)
                        if beach or (result[d][r][c] is not None and
                                     terrain[r][c] == 'water'):
                            choices.append((d, r, c, beach))
                            weights.append(weight)
                    # Tide pushes all depths horizontally; wind adds surface drift.
                    for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        weight = tideStrength * (1.0 if dr == tideDirection else
                                                0.15 if dc else 0.05)
                        if depth == 0:
                            weight += windStrength * max(0, dr * windRow + dc * windCol)
                        offer(depth, row + dr, col + dc, weight)
                    # Rising water can resuspend shallow litter; falling water
                    # can move it deeper. Deep litter can never move upward.
                    if depth > 0 and depth < lockedDepth and tideDirection == 1:
                        offer(depth - 1, row, col, 0.5 * tideStrength)
                    if tideDirection == -1:
                        offer(depth + 1, row, col, 0.5 * tideStrength)
                    d, r, c, beach = rng.choices(choices, weights=weights, k=1)[0]
                    if beach:
                        trashGrid[r][c].append(piece)
                        transferred += piece['mass']
                    else:
                        result[d][r][c].append(piece)
    return result, transferred
