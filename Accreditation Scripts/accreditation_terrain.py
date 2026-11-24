"""Controlled terrain accreditation. Run: python accreditation_terrain.py
Use --no-animation to save the final plot without opening a window.
Requires matplotlib and the updated trashInfo.py in the same directory.
The movement functions below are copied from main_physics_movement.py.
"""
import argparse
import math
import random
from pathlib import Path
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation
import trashInfo

SEED = 42
ROWS, COLS = 25, 41
HOURS = 240
PIECES = 120
VISIBLE = 40
MASS_G = 25.0
VOLUME = 25.0  # cm^3
WIND_SPEED = 25.0  # km/h; metadata only in current movement kernel
WEATHER = {"type": "windy", "severity": "strong", "wind_speed": WIND_SPEED,
           "pressure": 1015.0, "wind_direction": "E"}
TERRAINS = {"water": (1.8, "#6eb5d6"), "wet_sand": (0.55, "#d8b57a"),
            "dry_sand": (0.85, "#f2dba6"), "dirt": (0.45, "#87a46d")}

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
                # Relative drag acceleration based on material density and volume.
                density_factor = trashInfo.movementFactor(piece)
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


def make_piece(number):
    density = MASS_G / VOLUME
    return {"id": number, "material": "Plastic", "mass": MASS_G / 1000,
            "volume": VOLUME, "density": density,
            "densityFactor": trashInfo.REFERENCE_DENSITY / density,
            "windResistance": 1.0, "waterResistance": 1.0,
            "movementChanceMult": 1.0, "movementChanceDenom": 30}


def positions(grid):
    return {p["id"]: (r,c) for r,row in enumerate(grid)
            for c,cell in enumerate(row) for p in cell}


def run_experiment():
    start_rng = random.Random(SEED)
    starts = [(start_rng.randrange(ROWS), start_rng.randrange(COLS))
              for _ in range(PIECES)]
    histories, curves, results = {}, {}, {}
    print("TERRAIN ACCREDITATION | fixed plastic, free/unburied")
    print(f"{MASS_G:g} g | {VOLUME:g} cm^3 | wind {WIND_SPEED:g} km/h (metadata only)")
    print(f"{PIECES} pieces per terrain | {HOURS} hours | windy/strong")
    print(f"{'Terrain':12} {'Expected':>10} {'Observed':>10} {'Tiles/piece':>12} {'Check':>8}")
    for i,(kind,(factor,color)) in enumerate(TERRAINS.items()):
        rng = random.Random(SEED + 1 + i)
        terrain = [[kind]*COLS for _ in range(ROWS)]
        grid = [[[] for _ in range(COLS)] for _ in range(ROWS)]
        for n,(r,c) in enumerate(starts):
            grid[r][c].append(make_piece(n))
        old = positions(grid)
        histories[kind] = [old]
        curves[kind] = [0.0]
        total = 0
        for hour in range(1,HOURS+1):
            grid = moveTrash(grid, terrain, WEATHER, rng)
            new = positions(grid)
            assert new.keys() == old.keys(), "Missing trash ID"
            assert sum(len(cell) for row in grid for cell in row) == PIECES
            for n,(r,c) in new.items():
                r0,c0 = old[n]
                step = abs(r-r0)+abs(c-c0)
                assert step <= 1
                total += step
            histories[kind].append(new)
            curves[kind].append(total/PIECES)
            old = new
        trials = HOURS*PIECES
        expected = min(1.0, 1.75*1.6*factor*trashInfo.movementFactor(make_piece(0))*4/30)
        observed = total/trials
        tolerance = 3*math.sqrt(expected*(1-expected)/trials)+1/trials
        passed = abs(expected-observed) <= tolerance
        results[kind] = (expected,observed,passed)
        print(f"{kind:12} {expected:10.2%} {observed:10.2%} {total/PIECES:12.2f} {'PASS' if passed else 'FAIL':>8}")
    order = sorted(TERRAINS, key=lambda k:TERRAINS[k][0], reverse=True)
    passed = all(results[a][1] > results[b][1] for a,b in zip(order,order[1:]))
    print("Expected terrain ordering:", " > ".join(order))
    print("Observed terrain ordering:", "PASS" if passed else "FAIL")
    print("Rates within 3 standard errors:", "PASS" if all(v[2] for v in results.values()) else "FAIL")
    print("Internal verification only; terrain multipliers are not field-validated.")
    return histories,curves


def visualize(histories,curves,no_animation=False):
    fig = plt.figure(figsize=(13,8), layout="constrained")
    gs = fig.add_gridspec(2,3, width_ratios=[1,1,1.25])
    plot = fig.add_subplot(gs[:,2])
    plot.set(xlim=(0,HOURS),ylim=(0,max(c[-1] for c in curves.values())*1.1+1),
             xlabel="Simulated hours",ylabel="Mean cumulative tiles moved per piece",
             title="Movement comparison (all pieces)")
    plot.grid(alpha=.2)
    dots,lines,axes = {},{},{}
    line_colors = ["#2379a6", "#9a631d", "#c59b28", "#42723c"]
    for i,(kind,(factor,color)) in enumerate(TERRAINS.items()):
        ax = fig.add_subplot(gs[i//2,i%2]); axes[kind]=ax
        ax.set_facecolor(color)
        ax.set(xlim=(-.5,COLS-.5),ylim=(ROWS-.5,-.5),aspect="equal",xlabel="Column",ylabel="Row")
        ax.set_xticks(range(COLS),minor=True); ax.set_yticks(range(ROWS),minor=True)
        ax.grid(which="minor",alpha=.16); ax.tick_params(which="minor",length=0)
        dots[kind]=ax.scatter([],[],s=24,c="#242424",edgecolors="white",linewidths=.4)
        lines[kind],=plot.plot([],[],color=line_colors[i],lw=2,label=kind.replace("_"," ").title())
    plot.legend(loc="upper left")
    def draw(hour):
        fig.suptitle(f"Terrain accreditation | Hour {hour} | {MASS_G:g} g plastic | {VOLUME:g} cm³ | windy/strong")
        for kind,(factor,_) in TERRAINS.items():
            axes[kind].set_title(f"{kind.replace('_',' ').title()} | factor {factor:g} | {curves[kind][hour]:.1f} tiles/piece")
            dots[kind].set_offsets([(histories[kind][hour][n][1],histories[kind][hour][n][0]) for n in range(min(VISIBLE,PIECES))])
            lines[kind].set_data(range(hour+1),curves[kind][:hour+1])
        return list(dots.values())+list(lines.values())
    draw(HOURS)
    output=Path(__file__).with_name("accreditation_terrain.png")
    fig.savefig(output,dpi=150)
    if no_animation:
        plt.close(fig)
    else:
        draw(0)
        animation=FuncAnimation(fig,draw,frames=range(HOURS+1),interval=80,repeat=False)
        plt.show()
        return animation


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-animation",action="store_true")
    args=parser.parse_args()
    visualize(*run_experiment(),no_animation=args.no_animation)
