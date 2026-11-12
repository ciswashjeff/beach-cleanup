# Static water level with no weather (feet). Virginia Key average is about 1.1 ft.
BASE_LEVEL = 1.1


def wind_surge(weather):
    """North / northeast wind pushes water onto the beach."""
    if weather["wind_direction"] == "N" or weather["wind_direction"] == "NE":
        return weather["wind_speed"] * 0.04    # 25 mph -> about 1 ft
    return 0


def pressure_surge(weather):
    """Low air pressure lets water rise: 1 mb drop = about 0.033 ft (1 cm)."""
    return (1013 - weather["pressure"]) * 0.033


def water_level(weather):
    level = BASE_LEVEL

    if weather["type"] == "sunny":
        pass                                   # no change
    elif weather["type"] == "rainy":
        pass                                   # no change
    elif weather["type"] == "windy":
        level += wind_surge(weather)
    elif weather["type"] == "tropical storm":
        level += wind_surge(weather) + pressure_surge(weather)

    return level


def update_tides_grid(terrain_grid, start_terrain, level):
    """Move the water up or down the beach based on the water level.
 
    terrain_grid:  the grid that changes each step
    start_terrain: a copy of the grid from create_initial_grid (never changed)
    level:         answer from water_level(weather)
    """
    rows = len(terrain_grid)
    cols = len(terrain_grid[0])
 
    # How many rows past the normal shoreline the water comes in
    extra_rows = max(0, round((level - BASE_LEVEL) / FEET_PER_ROW))
 
    for c in range(cols):
        # Normal shoreline = first non-water row in the starting grid
        shoreline = 0
        while shoreline < rows and start_terrain[shoreline][c] == "water":
            shoreline += 1
 
        water_edge = shoreline + extra_rows
 
        for r in range(rows):
            if r < water_edge:
                terrain_grid[r][c] = "water"
            elif terrain_grid[r][c] == "water":
                # Water just left this tile
                if start_terrain[r][c] == "dirt":
                    terrain_grid[r][c] = "dirt"
                else:
                    terrain_grid[r][c] = "wet_sand"
 
    return terrain_grid
 
 
# ---- quick test ----
if __name__ == "__main__":
    sunny = {"type": "sunny", "wind_speed": 5, "wind_direction": "E", "pressure": 1018}
    windy = {"type": "windy", "wind_speed": 25, "wind_direction": "NE", "pressure": 1010}
    storm = {"type": "tropical storm", "wind_speed": 60, "wind_direction": "NE", "pressure": 985}
 
    for name, w in [("sunny", sunny), ("windy", windy), ("storm", storm)]:
        print(name, "water level:", round(water_level(w), 2), "ft")
 
    # Test with the group's grid
    import copy
    from initial_grid import create_initial_grid   # rename to your teammate's file name
 
    terrain, trash, beaches = create_initial_grid(20, 36)
    start_terrain = copy.deepcopy(terrain)
    symbols = {"water": "~", "wet_sand": ".", "dry_sand": ":", "dirt": "#"}
 
    for name, w in [("sunny", sunny), ("storm", storm), ("sunny again", sunny)]:
        update_tides_grid(terrain, start_terrain, water_level(w))
        print("\n" + name + ":")
        for row in terrain[:14]:
            print("".join(symbols[t] for t in row))
