"""Small integration checks; prints pass/fail totals, max 500 random draws."""
import random
import main
import cleaners
import initial_beach_grid
import trashInfo
import People_trash

passed = failed = 0

def verify(condition, description):
    global passed, failed
    if condition:
        passed += 1
    else:
        failed += 1
        print("FAILED:", description)

terrain, trash, _ = initial_beach_grid.createInitialGrid(20, 36)
verify(main.countTrash(trash) == 18, "initial trash count")
verify(all(isinstance(piece, dict) and piece["density"] == piece["mass"] / piece["volume"]
           for row in trash for cell in row for piece in cell), "trash dictionaries/density")
verify(not cleaners.isWalkable(0, 0, terrain), "water impassable")
verify(cleaners.isWalkable(19, 0, terrain), "inland walkable")
verify(main.checkIntervals() == 5, "minute resolution")
verify(len(main.buildWeekSequence(random.Random(2))) == 8, "week count")
verify(all(main.buildWeekSequence(random.Random(2)).count(w) == main.WEEK_REPEATS
           for w in main.WEATHER_STATES), "balanced week recurrence")

rng = random.Random(42)
weather = main.makeWeatherDetails("rainy", "medium", rng)
for _ in range(500):
    before = main.countTrash(trash)
    trash = main.moveTrash(trash, terrain, weather, rng)
    verify(before == main.countTrash(trash), "trash movement conservation")

People_trash.people.clear()
People_trash.addPeople(20, 20, terrain)
verify(all(People_trash.isWalkable(p["row"], p["col"], terrain)
           for p in People_trash.people), "people initialized on land")

# Ensure that cleaners collect lists of dictionaries (not just numeric cells).
newgrid = [[[] for _ in range(36)] for _ in range(20)]
newgrid[19][0].append(trashInfo.trashInfo(trashInfo.plastic, trashInfo.free))
worker = cleaners.createCleaner(19, 0, 2, 10)
verify(cleaners.pickUpTrash(worker, newgrid) == 1 and not newgrid[19][0]
       and worker["totalCollected"] == 1, "cleaner collects physical objects")

print("Integration tests passed:", passed)
print("Integration tests failed:", failed)
