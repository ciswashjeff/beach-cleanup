"""Hourly trash transport in the existing layered ocean grid.

Grid convention: oceanGrid[depth][row][col].  Depth 0 is the surface;
None means land or below the seabed; every valid cell is a list of trash
objects. Grid rows increase toward shore, columns increase east/right.

This is a stochastic, grid-based *illustrative* transport model, not a
calibrated hydrodynamics solver. All speed coefficients are tunable.

Wind direction is METEOROLOGICAL ('NE' means wind FROM the northeast).
Tidal current is a velocity (row, column), in grid cells per hour; positive
row = toward shore, positive column = right/east. Vertical current is in
layers per hour, positive downward. A tide height alone cannot supply a
current direction.

Only upper `surface_layers` feel wind/pressure. Deep layers respond solely
to tide/current. Absolute air pressure is used as a surface wind multiplier,
not as an independent directional force (which would require a pressure
*gradient*). Pressure without wind or current cannot create transport.
"""

import math
import random
from dataclasses import dataclass


# Rates are grid cells per hour, not physical metres per second. Tune these
# against observed wind-driven drift and local current measurements.
@dataclass(frozen=True)
class MovementConfig:
    surface_layers: int = 2
    wind_cells_per_hour_per_mps: float = 0.028
    near_surface_wind_fraction: float = 0.35
    reference_pressure_hpa: float = 1013.25
    pressure_gain_per_hpa: float = 0.012
    pressure_multiplier_min: float = 0.70
    pressure_multiplier_max: float = 1.60
    max_move_probability: float = 0.95


def _wind_vector(direction):
    """Unit transport vector (row, col), *toward* which the wind blows."""
    if direction is None or str(direction).strip().upper() in ('', 'CALM'):
        return 0.0, 0.0
    directions = {
        'N': (1., 0.), 'NE': (1., -1.), 'E': (0., -1.),
        'SE': (-1., -1.), 'S': (-1., 0.), 'SW': (-1., 1.),
        'W': (0., 1.), 'NW': (1., 1.),
    }
    key = str(direction).strip().upper()
    dr, dc = directions.get(key, (0.0, 0.0))
    magnitude = math.hypot(dr, dc)
    if magnitude == 0:
        return 0.0, 0.0
    return dr / magnitude, dc / magnitude


def _wind_velocity_mps(weather, config):
    # No implicit unit conversion: weather wind_speed MUST be m/s here.
    speed = float(weather.get('wind_speed', 0))
    pressure = float(weather.get('pressure', config.reference_pressure_hpa))
    direction = _wind_vector(weather.get('wind_direction', 'CALM'))
    # Lower pressure strengthens modeled upper-layer wind transport.
    modifier = max(config.pressure_multiplier_min,
                   min(config.pressure_multiplier_max,
                       1 + (config.reference_pressure_hpa - pressure)
                       * config.pressure_gain_per_hpa))
    speed_cells = speed * config.wind_cells_per_hour_per_mps * modifier
    return direction[0] * speed_cells, direction[1] * speed_cells


def _move_one_piece(position, velocity, rng, water_mask, max_probability):
    """Try one axial step using velocity-weighted direction probabilities.

    One step per hour per item prevents teleportation and a piece being
    processed twice. Probability lost at boundaries becomes 'stays put'.
    """
    d, r, c = position
    vd, vr, vc = velocity
    candidates = []
    for delta, magnitude in (
        ((1 if vd > 0 else -1, 0, 0), abs(vd)),
        ((0, 1 if vr > 0 else -1, 0), abs(vr)),
        ((0, 0, 1 if vc > 0 else -1), abs(vc)),
    ):
        if magnitude <= 0:
            continue
        nd, nr, nc = d + delta[0], r + delta[1], c + delta[2]
        if (0 <= nd < len(water_mask) and 0 <= nr < len(water_mask[0])
                and 0 <= nc < len(water_mask[0][0]) and water_mask[nd][nr][nc]):
            candidates.append(((nd, nr, nc), magnitude))
    total = sum(weight for _, weight in candidates)
    if total == 0:
        return position
    # Probability of any movement, scaled by combined velocity magnitude.
    threshold = min(max_probability, total)
    draw = rng.random()
    if draw >= threshold:
        return position
    draw = draw / threshold * total
    for target, weight in candidates:
        draw -= weight
        if draw < 0:
            return target
    return candidates[-1][0]


def move_ocean_trash(oceanGrid, weather, tide_current=(0.0, 0.0),
                     vertical_tide_current=0.0, *, seed=None, rng=None,
                     config=None):
    """Advance trash by ONE hourly timestep, returning (new_grid, stats).

    Parameters
    ----------
    oceanGrid: existing 3D grid; original is not modified.
    weather: {'wind_speed': number in m/s, 'wind_direction': 'NE',
              'pressure': number in hPa}; weather 'type' may also be present.
    tide_current: (row_velocity, column_velocity) in cells/hour.
    vertical_tide_current: depth_velocity in layers/hour, positive DOWN.
    seed: integer for an isolated reproducible one-hour experiment.
    rng: persistent random.Random instance for multi-hour simulations.
    config: optional parameter tuning.

    The returned stats report counts of pieces, depth changes and movement.
    Every input trash piece is preserved and processed once per hour.
    """
    if config is None:
        config = MovementConfig()

    tide_row, tide_col = tide_current
    tide_depth = vertical_tide_current
    wind_row, wind_col = _wind_velocity_mps(weather, config)
    generator = rng if rng is not None else random.Random(seed)
    # Create a fresh grid preserving all None seabed/land cells.
    updated = [[[None if cell is None else [] for cell in row]
                for row in layer] for layer in oceanGrid]
    mask = [[[cell is not None for cell in row] for row in layer]
            for layer in oceanGrid]
    stats = {'total': 0, 'moved': 0, 'stayed': 0,
             'changed_depth': 0, 'surface_moved': 0, 'deep_moved': 0}
    for d, layer in enumerate(oceanGrid):
        if d == 0:
            wind_factor = 1.0
        elif d < config.surface_layers:
            wind_factor = config.near_surface_wind_fraction
        else:
            wind_factor = 0.0
        velocity = (tide_depth,
                    tide_row + wind_factor * wind_row,
                    tide_col + wind_factor * wind_col)
        for r, row in enumerate(layer):
            for c, cell in enumerate(row):
                if cell is None:
                    continue
                for piece in cell:
                    target = _move_one_piece((d, r, c), velocity, generator,
                                             mask, config.max_move_probability)
                    nd, nr, nc = target
                    updated[nd][nr][nc].append(piece)
                    stats['total'] += 1
                    if target == (d, r, c):
                        stats['stayed'] += 1
                    else:
                        stats['moved'] += 1
                        stats['surface_moved' if d < config.surface_layers else 'deep_moved'] += 1
                        if nd != d:
                            stats['changed_depth'] += 1
    return updated, stats


# Alias for camelCase modules in the rest of the existing project.
moveOceanTrash = move_ocean_trash


def show_ocean(grid):
    """Print the positions and quantities of trash at each ocean depth."""
    for depth, layer in enumerate(grid):
        print(f"\nDepth {depth} ({'surface' if depth == 0 else 'underwater'}):")
        for row in layer:
            # . = empty water, 1-9 = trash count, # = seabed/land
            print(' '.join('#' if cell is None else
                           '.' if not cell else str(min(len(cell), 9))
                           for cell in row))


if __name__ == '__main__':
    # DEMO: Run this file by itself to see how the trash changes position.
    # Shape is oceanGrid[depth][row][column].
    grid = [[[[] for _ in range(12)] for _ in range(7)]
            for _ in range(4)]

    # Fake shallow area near the shore: not all depths exist everywhere.
    for depth in range(1, 4):
        for column in range(12):
            grid[depth][6][column] = None
    for depth in range(2, 4):
        for column in range(12):
            grid[depth][5][column] = None

    # Start with clusters of trash at both the surface and lower depths.
    for index in range(8):
        grid[0][2][3].append({'id': f'S{index}'})
        grid[1][3][8].append({'id': f'M{index}'})
        grid[3][1][6].append({'id': f'D{index}'})

    # These inputs can later come from the weather and tide modules.
    weather = {'type': 'windy', 'wind_speed': 18.0,
               'wind_direction': 'NW', 'pressure': 997.0}
    tide_current = (0.6, -0.35)  # toward shore, slightly left
    vertical_current = -0.2     # upward tidal mixing
    generator = random.Random(42)

    print('STARTING POSITIONS (24 pieces):')
    show_ocean(grid)

    for hour in range(1, 5):
        grid, stats = move_ocean_trash(
            grid, weather,
            tide_current=tide_current,
            vertical_tide_current=vertical_current,
            rng=generator
        )
        print('\n' + '=' * 16 + f' AFTER HOUR {hour} ' + '=' * 16)
        print(f"Moved: {stats['moved']}, Stayed: {stats['stayed']}, "
              f"Changed depth: {stats['changed_depth']}, "
              f"Total: {stats['total']}")
        show_ocean(grid)
