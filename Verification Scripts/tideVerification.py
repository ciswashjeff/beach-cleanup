
BASE_LEVEL = 1.1  # Baseline water level (feet)

if __name__ == "__main__":
    # Run this file directly to see the tides affect the curved beach.
    from ..initial_beach_grid import create_initial_grid
    from ..tideMovement_updated import wind_surge
    from ..tideMovement_updated import pressure_surge
    from ..tideMovement_updated import water_level
    from ..tideMovement_updated import create_elevation_grid
    from ..tideMovement_updated import update_tides_grid
    from ..tideMovement_updated import show_tide_demo
    

    terrain, trash, beaches = create_initial_grid(
        rows=20, cols=36, condition="shoreline", seed=42
    )
    elevation = create_elevation_grid(terrain)

    # Baseline -> wind-driven flooding -> baseline again.
    baseline_level = BASE_LEVEL
    windy_weather = {
        "type": "windy", "wind_speed": 25,
        "wind_direction": "NE", "pressure": 1010,
    }
    raised_level = water_level(windy_weather)

    before = update_tides_grid(terrain, elevation, baseline_level)
    flooded = update_tides_grid(terrain, elevation, raised_level)
    recovered = update_tides_grid(terrain, elevation, baseline_level)

    count_water = lambda grid: sum(tile == "water" for row in grid for tile in row)
    print(f"Baseline water level: {baseline_level:.2f} ft")
    print(f"Windy water level:    {raised_level:.2f} ft")
    print(f"Water tiles: {count_water(before)} -> {count_water(flooded)} "
          f"-> {count_water(recovered)}")
    print(f"Original terrain unchanged: {terrain == recovered}")
    print(f"Total trash unchanged: {sum(len(tile) for row in trash for tile in row)}")

    show_tide_demo(terrain, before, flooded, recovered,
                   save_path="tide_demo.png")
