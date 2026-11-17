# Beach simulation integration notes

## Running

Put all `.py` files in the **same directory**. Install: `pip install numpy pandas requests matplotlib`.

Run `python main.py`. To check modules run `python integration_verification.py` and `python cleanersTest.py`.

`main.py` is the simulation entry point; its configuration values are grouped at the top. `MAX_HOURS = 24` gives a quick one-day test; `MAX_HOURS = None` runs all eight configured weeks. `WEEK_REPEATS = 2` repeats each weather-favored week twice (each iteration of four favored types is shuffled). `DISPLAY_EVERY_HOURS` adjusts saved animation frame frequency, not the event clock.

The visualization depicts **water**, **wet sand/shoreline**, **dry sand**, and **dirt** with plastic/glass overlays. The last frame is saved to `beach_final.png`. The animation opens when a Matplotlib interactive backend is in use. Some headless or notebook environments may need an interactive backend.

## Modified existing files

- `cleaners.py`: added missing `import random`; fixed undefined `beachGrid` references to use the provided `terrainGrid`; allowed string-valued `water` terrain; `checkTrashVision` now works with trash lists as well as earlier integer-count grids; `pickUpTrash` now removes whole trash dictionaries from the list and still accepts integer-count grids for existing tests. Capacity is **piece count**, not mass. Original simple behavior otherwise retained.
- `People_trash.py`: `addPeople` optionally takes `terrainGrid` for rectangular, land-only initialization; `isWalkable` now recognizes string-valued `water`; `litterProb` optionally examines the actual per-cell trash lists for nearby litter. It still creates coordinate events, which `main.py` converts into full `trashInfo` dictionaries. The original parameters remain valid.
- `tideMovement_updated.py`: recognizes `"tropical"` (the state in `combined_weather_markov.py`) as well as the old `"tropical storm"` spelling for storm surge calculations.

## Original files left unchanged

- `initial_beach_grid.py`, `trashInfo.py`, `combined_weather_markov.py`, `cleanersTest.py`, `people_verification.py`, `README.md`.
- `people_verification.py` is not runnable as a standalone module as supplied because it calls unqualified functions without importing `People_trash`; kept intact rather than rewriting teammates' tests.

## Added files

- `main.py`: orchestrates clock, weather, weather-favored repeated weeks, people, cleaners, tide flooding, per-item litter creation, provisional trash transport, Matplotlib visualization, and mass-balance by **item count**.
- `integration_verification.py`: verifies 500 random transport updates conserve trash and checks major module interfaces.

## Scientific/modeling limitations to calibrate

1. `combined_weather_markov.py` estimates **weekly** transitions from daily measurements aggregated to Monday-Sunday weeks. It does **not** provide an hourly Markov transition matrix. Therefore the default `EXAMPLE_HOURLY_MATRIX` in `main.py` is deliberately illustrative, not trained. Setting `USE_HISTORICAL_WEATHER=True` downloads the historical data but still uses an *assumed* 88% hourly persistence with relative transition weights inferred from weekly history. **This is not a scientifically validated hourly model.** Historical tropical transitions are missing unless `TROPICAL_WEEKS` is populated, so a small assumed probability is added when historical mode is enabled.
2. `WEEK_BIAS = 3.5` multiplies the probability of the favored type and renormalizes. This is a simulation experiment parameter, not estimated from the weather data.
3. The trash transport in `main.moveTrash()` is new because the uploaded files contain attributes but no working transport routine. Direction and probabilities are simplified. Wind-resistance, water-resistance, density, burial, severity, and surface type affect the odds. The original `buoyancy` attribute is **not** used because transport is presently 2D.
4. Only **2D** beach trash is initialized: `includeOcean=False`. `initial_beach_grid.py` supports a 3D ocean grid, but no uploaded function transports or cleans trash across depth layers. Enabling 3D would require a separate depth-aware movement and accounting implementation.
5. Tide movement changes tile classification but does not physically displace trash by itself. `main.moveTrash()` uses the updated tile classification for transport. To avoid a weather surge flooding **every** cell on a finite grid, `main.py` caps tide elevation below the inland edge. This is an artificial simulation boundary, not a physical tide estimate.
6. People and cleaners that become submerged from changes in flooded terrain are moved to random safe cells; this is a simplified relocation rule. They do not move into water.
7. `People_trash.litterProb` retains the submitted *4% per-call* chance and 20 percentage-point near-trash increase. The main simulation calls it **hourly**, not on each five-minute movement; this distinction is important for time calibration.
8. Weather changes, trash updates, and cleaning at time zero are scheduled on the minute clock, while the snapshot marked `Hour 1` reflects the first complete hour. `main.py` tracks all pieces using the invariant `starting + generated = remaining + collected`.
9. The modules use Python's `random`; `main.py` seeds it for consistent experiments. Some module initializers save/restore random state. If you move to multi-run experimental comparisons, control people/cleaner counts and intervention protocols independently of weather to avoid confounding effects.
