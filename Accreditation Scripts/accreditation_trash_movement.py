"""Controlled internal verification of the beach trash movement model.
Run: python accreditation_trash_movement.py
Headless: python accreditation_trash_movement.py --no-animation
Requires matplotlib and the updated trashInfo.py in the same folder.
The movement kernel is copied unchanged from main_physics_movement.py.
Numerical wind speed is fixed metadata: the existing kernel uses weather
category and severity, not wind speed itself. This is not field validation.
"""
import argparse
import random
import math
from pathlib import Path
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation
from matplotlib.lines import Line2D
import trashInfo

# Experiment settings
SEED = 42
ROWS, COLS = 25, 41
HOURS = 240
PIECES_PER_GROUP = 120
VISIBLE_PER_GROUP = 10
WIND_SPEED = 25.0  # km/h; not directly consumed by the copied kernel
WEATHER = {"type": "windy", "severity": "strong", "wind_speed": WIND_SPEED,
           "pressure": 1015.0, "wind_direction": "E"}
VOLUME = 25.0  # cm^3, identical for every piece
MASSES = (25.0, 35.0, 62.5)  # grams; densities 1.0, 1.4, 2.5 g/cm^3
BURIAL = {"Free": 1.0, "Buried": 0.5}
WIND_RESISTANCE = 1.0  # intentionally equal, even for glass-like densities
COLORS = ("#2275b4", "#d97706", "#803b99")

# Original main.py movement functions (unchanged)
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


def make_piece(mass, state, group, number):
    density = mass / VOLUME
    return {"id": (group, number), "material": "Controlled test piece",
            "mass": mass / 1000.0, "volume": VOLUME, "density": density,
            "densityFactor": trashInfo.REFERENCE_DENSITY / density,
            "windResistance": WIND_RESISTANCE, "waterResistance": 1.0,
            "movementChanceMult": BURIAL[state], "movementChanceDenom": 30}


def expected_probability(piece):
    # Same dry-sand/windy/strong terms as the original movement kernel.
    return min(1.0, 1.75 * 1.6 * 0.85 * piece["windResistance"] *
               trashInfo.movementFactor(piece) * piece["movementChanceMult"] /
               piece["movementChanceDenom"] * 4)


def positions(grid):
    return {p["id"]: (r, c) for r, row in enumerate(grid)
            for c, cell in enumerate(row) for p in cell}


def run_experiment():
    rng = random.Random(SEED)
    terrain = [["dry_sand"] * COLS for _ in range(ROWS)]
    grid = [[[] for _ in range(COLS)] for _ in range(ROWS)]
    groups = [(m, b) for m in MASSES for b in BURIAL]
    # Every group starts at the same coordinates, sampled once for a fair test.
    starts = [(rng.randrange(ROWS), rng.randrange(COLS))
              for _ in range(PIECES_PER_GROUP)]
    probabilities = []
    for g, (mass, state) in enumerate(groups):
        probabilities.append(expected_probability(make_piece(mass, state, g, 0)))
        for n, (r, c) in enumerate(starts):
            grid[r][c].append(make_piece(mass, state, g, n))
    old = positions(grid)
    history = [old]
    totals = [0] * len(groups)
    curves = [[0.0] for _ in groups]
    for hour in range(1, HOURS + 1):
        grid = moveTrash(grid, terrain, WEATHER, rng)
        new = positions(grid)
        assert new.keys() == old.keys(), "Trash was lost or duplicated"
        for ident, (r, c) in new.items():
            r0, c0 = old[ident]
            step = abs(r-r0) + abs(c-c0)
            assert step <= 1, "A piece moved more than one tile"
            totals[ident[0]] += step
        for g in range(len(groups)):
            curves[g].append(totals[g] / PIECES_PER_GROUP)
        history.append(new)
        old = new
    print("\nCONTROLLED TRASH MOVEMENT ACCREDITATION")
    print(f"Dry sand | {WEATHER['type']}/{WEATHER['severity']} | wind {WIND_SPEED} km/h (metadata only)")
    print(f"{HOURS} hours | {PIECES_PER_GROUP} pieces per group | volume {VOLUME} cm^3")
    print(f"{'Mass(g)':>8} {'Burial':>8} {'Expected':>10} {'Observed':>10} {'Tiles/piece':>12} {'Check':>8}")
    checks = []
    trials = HOURS * PIECES_PER_GROUP
    for g, (mass, state) in enumerate(groups):
        p = probabilities[g]
        observed = totals[g] / trials
        tolerance = 3 * math.sqrt(p * (1-p) / trials) + 1/trials
        passed = abs(observed - p) <= tolerance
        checks.append(passed)
        print(f"{mass:8.1f} {state:>8} {p:10.3%} {observed:10.3%} {curves[g][-1]:12.2f} {'PASS' if passed else 'FAIL':>8}")
    mass_check = all(totals[i] > totals[i+2] > totals[i+4] for i in (0,1))
    burial_check = all(totals[i] > totals[i+1] for i in (0,2,4))
    print(f"\nHeavier pieces move less (both burial states): {'PASS' if mass_check else 'FAIL'}")
    print(f"Buried pieces move less (all masses): {'PASS' if burial_check else 'FAIL'}")
    print(f"Observed rates within 3 standard errors of model: {'PASS' if all(checks) else 'FAIL'}")
    print("Internal model verification only; no empirical movement data used.")
    return groups, history, curves


def visualize(groups, history, curves, no_animation=False):
    fig, (ax, plot) = plt.subplots(1, 2, figsize=(13, 6), gridspec_kw={"width_ratios": [1.15, 1]})
    fig.subplots_adjust(bottom=.20, top=.84, wspace=.30)
    fig.suptitle("Controlled trash movement | Dry sand only", fontsize=15)
    ax.set_facecolor("#f2dba6")
    ax.set(xlim=(-.5,COLS-.5), ylim=(ROWS-.5,-.5), xlabel="Sand column", ylabel="Sand row", aspect="equal")
    ax.set_xticks(range(COLS), minor=True); ax.set_yticks(range(ROWS), minor=True)
    ax.grid(which="minor", color="#d8b57a", alpha=.25)
    plot.set(xlim=(0,HOURS), ylim=(0,max(c[-1] for c in curves)*1.1+1), xlabel="Simulated hours", ylabel="Mean cumulative tiles moved per piece", title="Movement comparison (all pieces)")
    plot.grid(alpha=.2)
    dots=[]; lines=[]; legend=[]
    for g,(mass,state) in enumerate(groups):
        color=COLORS[g//2]; marker="o" if state=="Free" else "s"
        dots.append(ax.scatter([],[],s=45,marker=marker,facecolors=color if state=="Free" else "none",edgecolors=color,linewidths=1.4))
        line,=plot.plot([],[],color=color,linestyle="-" if state=="Free" else "--",linewidth=2)
        lines.append(line)
        legend.append(Line2D([],[],color=color,marker=marker,markerfacecolor=color if state=="Free" else "none",linestyle=line.get_linestyle(),label=f"{mass:g} g / {state}"))
    fig.legend(handles=legend,loc="lower center",ncol=3,frameon=False)
    def draw(hour):
        ax.set_title(f"Hour {hour} | {VISIBLE_PER_GROUP} displayed per group")
        for g in range(len(groups)):
            # Tiny fixed display offset makes initially overlapping groups visible.
            offset_x = (g % 3 - 1)*.20; offset_y = (g//3-.5)*.25
            dots[g].set_offsets([(history[hour][g,n][1]+offset_x,history[hour][g,n][0]+offset_y) for n in range(min(VISIBLE_PER_GROUP,PIECES_PER_GROUP))])
            lines[g].set_data(range(hour+1),curves[g][:hour+1])
        return dots+lines
    draw(HOURS)
    output=Path(__file__).with_name("accreditation_trash_movement.png")
    fig.savefig(output,dpi=160)
    print(f"Saved final visualization: {output}")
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
