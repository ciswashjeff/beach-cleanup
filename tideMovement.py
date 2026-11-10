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


def update_tides_grid(grid, elevation, level):
    """Any tile lower than the water becomes water.
    grid: 2D list of tile names, elevation: 2D list of heights in feet."""
    for r in range(len(grid)):
        for c in range(len(grid[r])):
            if elevation[r][c] <= level:
                grid[r][c] = "water"
            elif grid[r][c] == "water":
                grid[r][c] = "wet sand"        # water just left this tile
    return grid


# ---- quick test ----
if __name__ == "__main__":
    sunny = {"type": "sunny", "wind_speed": 5, "wind_direction": "E", "pressure": 1018}
    windy = {"type": "windy", "wind_speed": 25, "wind_direction": "NE", "pressure": 1010}
    storm = {"type": "tropical storm", "wind_speed": 60, "wind_direction": "NE", "pressure": 985}

    for name, w in [("sunny", sunny), ("windy", windy), ("storm", storm)]:
        print(name, "water level:", round(water_level(w), 2), "ft")
