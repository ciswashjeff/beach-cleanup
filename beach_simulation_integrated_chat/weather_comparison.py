"""Compare four fixed weekly weather regimes using the existing beach model.
Run alongside main.py: python weather_comparison.py
Use --hours 24 --offline for a quick test; --no-animation for a static image.
The weekly regime is fixed, but the original conditional hourly Markov chain
still permits all nine hourly states (70% preferred type by default).
"""
import argparse
from matplotlib.widgets import Slider, RadioButtons
from collections import Counter
import main as model
from main import *  # Reuse the original settings, helpers and project modules.

WEEK_TYPES = ("rainy", "windy", "tropical", "sunny")
OUTPUT_IMAGE = "weather_comparison_final.png"
HEATMAP_IMAGE = "weather_comparison_heatmap_final.png"
DENSITY_IMAGE = "weather_comparison_density_final.png"
DENSITY_WINDOW = 5
MOVEMENT_IMAGE = "weather_comparison_material_movement.png"
ANIMATION_SPEED = 1.5  # 50% faster playback; does not change simulated time.


def comparison_snapshot(terrain, trashGrid, workers, hour, favored, details,
                        created, oceanGrid, externalTrash):
    frame = model.snapshot(terrain, trashGrid, workers, hour, favored, details, created)
    # Compact arrays keep eight weeks of four beaches manageable in memory.
    frame["terrain"] = np.array([[TERRAIN_TYPES.index(t) for t in row]
                                 for row in terrain], dtype=np.uint8)
    for material in ("plastic", "glass"):
        frame[material] = np.asarray(frame[material], dtype=np.int32)
    frame["ocean_mass"] = oceanMovement.countOceanTrash(oceanGrid)
    frame["hidden_mass"] = countTrash(externalTrash)
    frame["visible_mass"] = countTrash(trashGrid)
    frame["visitors"] = len(People_trash.people)
    frame["removed"] = sum(w["totalCollected"] for w in workers)
    return frame


def simulate(weekWeather, hours):
    """Run one independent beach with exactly the original event schedule."""
    tick_minutes = model.checkIntervals()
    random.seed(SEED)
    rng = random.Random(SEED)
    # The weather module stores its state globally. Reset it for each beach,
    # retaining the already trained conditional transition matrices.
    combined_weather_markov._weekly_current = weekWeather
    combined_weather_markov._hourly_current = None
    combined_weather_markov._generator = np.random.default_rng(SEED)
    current, severity = combined_weather_markov.next_hourly_weather()
    # main.createPeopleAndCleaners clears visitors but not existing cleaners.
    cleaners.cleaners.clear()
    hourly_counts = Counter({current: 1})
    originalTerrain, trashGrid, _beachZones, oceanGrid = initial_beach_grid.createInitialGrid(
        ROWS, COLS, condition="shoreline", seed=SEED, includeOcean=True,
        depthLevels=OCEAN_DEPTH_LEVELS)
    previousTideLevel = tideMovement.BASE_LEVEL
    oceanIncoming = 0.0
    oceanOutgoing = 0.0
    oceanRng = random.Random(SEED + 2)

    # ADDED: Generate a separately stored hidden perimeter with the same helper.
    externalOriginalTerrain, externalTrash = createExternalGrid(originalTerrain, rng)

    # ADDED: Build the full-area elevation once, using the original tide module.
    # The central rectangle is temporarily filled with visible terrain because
    # the hidden terrain reserves those positions as None.
    combinedOriginal, _combinedTrash = mergeGrids(
        originalTerrain, trashGrid, externalOriginalTerrain, externalTrash)
    externalElevation = tideMovement.create_elevation_grid(combinedOriginal)
    externalTerrain = externalOriginalTerrain
    elevation = tideMovement.create_elevation_grid(originalTerrain)
    tideCap = maxWaterLevel(originalTerrain, elevation)
    workers = createPeopleAndCleaners(originalTerrain, rng)
    details = makeWeatherDetails(current, severity, rng)
    terrain = originalTerrain
    created = 0
    frames = [comparison_snapshot(terrain, trashGrid, workers, 0, weekWeather,
                                  details, 0, oceanGrid, externalTrash)]
    # Track transport-only net changes in visible tile occupancy by material.
    movement = {material: 0 for material in ("plastic", "glass")}
    frames[0]["material_movement"] = movement.copy()

    def material_counts():
        frame = model.snapshot(terrain, trashGrid, workers, 0, weekWeather, details, created)
        return {material: np.array(frame[material], dtype=np.int64, copy=True)
                for material in movement}

    def record_transport(before):
        after = material_counts()
        for material in movement:
            delta = after[material] - before[material]
            gains = np.maximum(delta, 0).sum()
            losses = np.maximum(-delta, 0).sum()
            # A move within the beach produces a gain and loss; count once.
            # Boundary entries/exits also contribute. Opposing moves may cancel.
            movement[material] += int(max(gains, losses))

    # MODIFIED: Initial mass includes visible trash and the external reservoir.
    startingTrash = (countTrash(trashGrid) + countTrash(externalTrash)
                     + oceanMovement.countOceanTrash(oceanGrid))
    # ADDED: Cumulative boundary movement counts repeated crossings if they occur.
    incomingTotal = 0.0
    outgoingTotal = 0.0

    for minute in range(0, hours * 60, tick_minutes):
        favored = weekWeather

        if minute % WEATHER_MINUTES == 0:
            # Hour zero was selected before the loop; advance on later hours.
            if minute > 0:
                current, severity = combined_weather_markov.next_hourly_weather()
                hourly_counts[current] += 1
                details = makeWeatherDetails(current, severity, rng)
            # Pass this hour's sampled wind speed, direction and pressure to tide.
            tideLevel = tideMovement.water_level(details)
            # MODEL LIMITATION: extreme illustrative surges can submerge the
            # entire finite grid, leaving nowhere for people to stand. Cap
            # inundation just below the most-inland row's minimum elevation,
            # preserving a narrow emergency dry strip instead of crashing.
            # This is a boundary assumption, not an observed tide constraint.
            tideLevel = min(tideLevel, tideCap)
            terrain = tideMovement.update_tides_grid(
                originalTerrain, elevation, tideLevel)

            # ADDED: Apply the identical water level to the hidden perimeter.
            floodedExternal = tideMovement.update_tides_grid(
                combinedOriginal, externalElevation, tideLevel)
            externalTerrain = [row.copy() for row in floodedExternal]
            # ADDED: Keep the visible center excluded from the hidden terrain.
            for row in range(ROWS):
                for col in range(COLS):
                    externalTerrain[row + EXTERNAL_BORDER][col + EXTERNAL_BORDER] = None
                
            # MODIFIED:
            # Update beach attendance based on the current weather.
            # Tropical storms remove all visitors, while rainy weather
            # reduces the number of people on the beach.
            updateVisitors(details, terrain)
            # Weather-inundated people and cleaners are repositioned onto
            # walkable tiles to keep all subsequent moves physically valid.
            safe = [(r, c) for r, line in enumerate(terrain)
                    for c in range(len(line)) if cleaners.isWalkable(r, c, terrain)]
            if not safe:
                raise RuntimeError("Weather flooded every walkable tile")
            for person in People_trash.people:
                if not People_trash.isWalkable(person["row"], person["col"], terrain):
                    person["row"], person["col"] = rng.choice(safe)
                    person["previousPosition"] = None
            for worker in workers:
                if not cleaners.isWalkable(worker["row"], worker["col"], terrain):
                    worker["row"], worker["col"] = rng.choice(safe)
                    worker["previousPosition"] = None
                if not cleaners.isWalkable(worker["startRow"], worker["startCol"], terrain):
                    worker["startRow"], worker["startCol"] = worker["row"], worker["col"]

        if minute % PEOPLE_MINUTES == 0:
            for person in People_trash.people:
                People_trash.moveRandomly(person, terrain)
        if minute % LITTER_MINUTES == 0:
            created += depositPeopleLitter(terrain, trashGrid, rng)
        if minute % TRASH_MINUTES == 0:
            # MODIFIED: Move both grids together using the ORIGINAL moveTrash().
            # One movement update can carry objects onto or off the visible beach.
            before = material_counts()
            trashGrid, externalTrash, movedIn, movedOut = moveTrashAcrossBoundary(
                trashGrid, externalTrash, terrain, externalTerrain, details, rng)
            incomingTotal += movedIn
            outgoingTotal += movedOut
            record_transport(before)
        # Ocean transport uses the same hourly weather and capped tide level.
        # Run after 2D transport so newly stranded pieces do not move twice.
        if minute % WEATHER_MINUTES == 0:
            before = material_counts()
            oceanGrid, stranded, entered = moveOceanBothWays(
                oceanGrid, trashGrid, terrain, details, tideLevel,
                previousTideLevel, oceanRng)
            oceanOutgoing += entered
            previousTideLevel = tideLevel
            oceanIncoming += stranded
            record_transport(before)
        if (minute >= CLEANER_INTERVAL
                and minute % CLEANER_INTERVAL < CLEANER_DURATION
                and minute % CLEANER_MINUTES == 0):
        
            for worker in workers:
                cleaners.cleanerMovement(worker, terrain, trashGrid)
        if (minute + tick_minutes) % 60 == 0:
            hour = (minute + tick_minutes) // 60
            # Record every hour for the heat-map slider.
            frames.append(comparison_snapshot(terrain, trashGrid, workers,
                hour, favored, details, created, oceanGrid, externalTrash))
            frames[-1]["material_movement"] = movement.copy()
    removed = sum(w["totalCollected"] for w in workers)
    remaining = countTrash(trashGrid) + countTrash(externalTrash) + oceanMovement.countOceanTrash(oceanGrid)
    if not math.isclose(remaining + removed, startingTrash + created, rel_tol=1e-9, abs_tol=1e-9):
        raise RuntimeError(f"Mass conservation failed for {weekWeather}")
    print(f"{weekWeather.title()}: initial {startingTrash:.3f} kg | added {created:.3f} kg | "
          f"collected {removed:.3f} kg | remaining {remaining:.3f} kg | "
          f"ocean-to-beach {oceanIncoming:.3f} kg | beach-to-ocean {oceanOutgoing:.3f} kg | "
          f"hourly weather counts: {dict(hourly_counts)}", flush=True)
    return frames


def visualize_comparison(results, animate=True):
    fig, axes = plt.subplots(2, 2, figsize=(13, 10))
    fig.subplots_adjust(top=.90, bottom=.10, hspace=.35, wspace=.12)
    cmap = ListedColormap(TERRAIN_COLORS)
    legend = [Patch(color=color, label=tile.replace("_", " ").title())
              for tile, color in zip(TERRAIN_TYPES, TERRAIN_COLORS)]
    legend += [Line2D([], [], marker="o", linestyle="None", color="#bf3126", label="Plastic"),
               Line2D([], [], marker="s", linestyle="None", color="#542f98", label="Glass"),
               Line2D([], [], marker="x", linestyle="None", color="black", label="Cleaner")]
    fig.legend(handles=legend, loc="lower center", ncol=7, fontsize=9)
    artists = []
    for ax, week in zip(axes.flat, WEEK_TYPES):
        frame = results[week][0]
        image = ax.imshow(frame["terrain"], cmap=cmap, vmin=0, vmax=3, interpolation="nearest")
        plastic = ax.scatter([], [], marker="o", c="#bf3126", edgecolors="white", linewidths=.4)
        glass = ax.scatter([], [], marker="s", c="#542f98", edgecolors="white", linewidths=.4)
        workers = ax.scatter([], [], marker="x", c="black", s=65)
        ax.set(xlim=(-.5, COLS-.5), ylim=(ROWS-.5, -.5), xlabel="Beach column", ylabel="Beach row")
        # ADDED: Text-only hourly wind display for this beach.
        windText = ax.text(.98, .98, "", transform=ax.transAxes,
                           ha="right", va="top", fontsize=9, zorder=10,
                           bbox=dict(facecolor="white", alpha=.85, edgecolor="none", pad=3))
        artists.append((ax, week, image, plastic, glass, workers, windText))
    def draw(index):
        hour = results[WEEK_TYPES[0]][index]["hour"]
        fig.suptitle(f"Fixed weekly weather comparison | Hour {hour} / {results[WEEK_TYPES[0]][-1]['hour']}", fontsize=15)
        for ax, week, image, plastic, glass, workers, windText in artists:
            frame = results[week][index]
            image.set_data(frame["terrain"])
            windText.set_text(f"Wind FROM {frame['wind_direction']} | {frame['wind_speed']:.1f} km/h")
            for key, scatter in (("plastic", plastic), ("glass", glass)):
                grid = frame[key]
                rr, cc = np.nonzero(grid)
                scatter.set_offsets(np.column_stack((cc, rr)))
                scatter.set_sizes(25 + 16 * np.minimum(grid[rr, cc], 8))
            workers.set_offsets(np.asarray([(c, r) for r, c in frame["cleaners"]]).reshape(-1, 2))
            pieces = int(frame["plastic"].sum() + frame["glass"].sum())
            ax.set_title(f"{week.title()} weeks | Hourly: {frame['weather']} ({frame['severity']})\n"
                         f"Beach: {pieces} pieces / {frame['visible_mass']:.2f} kg | Visitors: {frame['visitors']}\n"
                         f"Ocean: {frame['ocean_mass']:.2f} kg | Hidden: {frame['hidden_mass']:.2f} kg", fontsize=10)
        return []
    n = len(results[WEEK_TYPES[0]])
    draw(n-1)
    fig.savefig(OUTPUT_IMAGE, dpi=150)
    if animate:
        draw(0)
        animation = FuncAnimation(fig, draw, frames=list(range(0, n-1, DISPLAY_EVERY_HOURS)) + [n-1], interval=max(1, round(ANIMATION_INTERVAL_MS / ANIMATION_SPEED)), repeat=False)
        plt.show()
        return animation
    plt.close(fig)
    return None


def regional_density(counts, window=DENSITY_WINDOW):
    """Count pieces in a centered neighborhood; outside visible grid is excluded."""
    if window < 1 or window % 2 == 0:
        raise ValueError("Density window must be a positive odd integer")
    radius = window // 2
    padded = np.pad(counts, ((radius, radius), (radius, radius)), mode="constant")
    # Integral image gives the neighborhood sum without SciPy.
    integral = np.pad(padded, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    return (integral[window:, window:] - integral[:-window, window:]
            - integral[window:, :-window] + integral[:-window, :-window])


def visualize_heatmaps(results, interactive=True):
    """Switch between exact counts and regional counts at any recorded hour."""
    hours = np.array([frame["hour"] for frame in results[WEEK_TYPES[0]]])
    exact = {week: [f["plastic"] + f["glass"] for f in results[week]]
             for week in WEEK_TYPES}
    regional = {week: [regional_density(grid).astype(np.int32)
                       for grid in exact[week]] for week in WEEK_TYPES}
    datasets = {"Exact locations": exact, "Regional density": regional}
    peaks = {mode: max(1, max(int(grid.max()) for grids in data.values()
                             for grid in grids)) for mode, data in datasets.items()}
    labels = {"Exact locations": "Trash pieces per tile (plastic + glass)",
              "Regional density": f"Trash pieces in {DENSITY_WINDOW} x {DENSITY_WINDOW} neighborhood"}
    fig, axes = plt.subplots(2, 2, figsize=(13, 9))
    fig.subplots_adjust(left=.08, right=.85, bottom=.22, top=.88,
                        hspace=.36, wspace=.25)
    images = []
    for ax, week in zip(axes.flat, WEEK_TYPES):
        image = ax.imshow(exact[week][-1], cmap="hot_r", vmin=0,
                          vmax=peaks["Exact locations"], interpolation="nearest")
        ax.set(xlabel="Beach column", ylabel="Beach row")
        images.append(image)
    cax = fig.add_axes([.89, .27, .023, .55])
    colorbar = fig.colorbar(images[0], cax=cax)
    slider_ax = fig.add_axes([.17, .13, .65, .035])
    slider = Slider(slider_ax, "Hour", int(hours[0]), int(hours[-1]),
                    valinit=int(hours[-1]), valstep=hours, valfmt="%0.0f")
    mode_ax = fig.add_axes([.17, .025, .29, .085])
    modes = RadioButtons(mode_ax, tuple(datasets), active=1)
    fig.text(.49, .065, "Regional view counts nearby pieces, not just the center tile.\n"
             "Outside the visible grid is excluded. Shared scale within each mode.", fontsize=9)

    def update(_=None):
        index = int(np.argmin(np.abs(hours - slider.val)))
        hour = int(hours[index])
        mode = modes.value_selected
        fig.suptitle(f"{mode} | Hour {hour} / {hours[-1]}  "
                     f"(Day {hour / 24:.2f})", fontsize=15)
        for ax, week, image in zip(axes.flat, WEEK_TYPES, images):
            frame = results[week][index]
            image.set_data(datasets[mode][week][index])
            image.set_clim(0, peaks[mode])
            ax.set_title(f"{week.title()} weeks | {exact[week][index].sum()} pieces\n"
                         f"Hourly: {frame['weather']} ({frame['severity']})")
        colorbar.update_normal(images[0])
        colorbar.set_label(labels[mode])
        fig.canvas.draw_idle()

    slider.on_changed(update)
    modes.on_clicked(update)
    modes.set_active(0)
    fig.savefig(HEATMAP_IMAGE, dpi=150)
    modes.set_active(1)
    fig.savefig(DENSITY_IMAGE, dpi=150)
    if interactive:
        plt.show()
    else:
        plt.close(fig)
    return fig, slider, modes


def visualize_material_movement(results, interactive=True):
    """Compare cumulative transport-only net tile changes, not distance traveled."""
    fig, axes = plt.subplots(2, 2, figsize=(13, 9), sharex=True, sharey=True)
    for ax, week in zip(axes.flat, WEEK_TYPES):
        frames = results[week]
        hours = [frame["hour"] for frame in frames]
        for material, color in (("plastic", "#bf3126"), ("glass", "#542f98")):
            values = [frame["material_movement"][material] for frame in frames]
            ax.plot(hours, values, color=color, linewidth=2, label=material.title())
        ax.set(title=week.title() + " weeks", xlabel="Simulated hour",
               ylabel="Cumulative net piece movements (minimum)")
        ax.grid(alpha=.25)
        ax.set_ylim(bottom=0)
        ax.legend()
    fig.suptitle("Plastic vs. glass transport by weekly weather", fontsize=16)
    fig.text(.5, .025, "Visible beach only: net tile changes during wind/tide transport and two-way ocean exchange.\n"
             "Litter creation and cleaning excluded. Opposing moves can cancel; not individual travel distance.",
             ha="center", fontsize=10)
    fig.tight_layout(rect=(0, .08, 1, .95))
    fig.savefig(MOVEMENT_IMAGE, dpi=150)
    if interactive:
        plt.show()
    else:
        plt.close(fig)
    return fig


def run_comparison(hours=None, use_historical=None, animate=None):
    max_hours = WEEK_REPEATS * len(WEATHER_STATES) * HOURS_PER_WEEK
    if hours is None:
        hours = MAX_HOURS if MAX_HOURS is not None else max_hours
    if not isinstance(hours, int) or not 0 < hours <= max_hours:
        raise ValueError(f"hours must be between 1 and {max_hours}")
    if WEATHER_MINUTES != 60 or HOURS_PER_WEEK != 168 or DISPLAY_EVERY_HOURS <= 0:
        raise ValueError("Invalid weather or display interval")
    if use_historical is None:
        use_historical = USE_HISTORICAL_WEATHER
    if animate is None:
        animate = SHOW_ANIMATION
    combined_weather_markov.initialize_weather(seed=SEED, use_historical=use_historical)
    print(f"Comparing {hours} hours per beach | {combined_weather_markov.get_weather_summary()['source']}", flush=True)
    results = {}
    for week in WEEK_TYPES:
        print(f"Running {week} weeks...", flush=True)
        results[week] = simulate(week, hours)
    visualize_comparison(results, animate)
    visualize_heatmaps(results, interactive=animate)
    visualize_material_movement(results, interactive=animate)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hours", type=int, help="Shorter test duration")
    parser.add_argument("--offline", action="store_true", help="Use illustrative weather probabilities, not historical training")
    parser.add_argument("--no-animation", action="store_true", help="Save final comparison, heat-map and movement images without interactive windows")
    args = parser.parse_args()
    run_comparison(args.hours, False if args.offline else None,
                   False if args.no_animation else None)
