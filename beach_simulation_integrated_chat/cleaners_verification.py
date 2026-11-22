import cleaners
import random
#assumes 4 tile types
#only tests across one beach type
beachGrid = [
    [2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2],
    [2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2],
    [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1],
    [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1],
    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    [3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3],
    [3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3]
    ]
    

trashGrid = [
    [0, 0, 2, 0, 0, 1, 0, 0, 3, 0, 0, 0, 2, 0],
    [0, 1, 0, 0, 4, 0, 0, 0, 0, 2, 0, 1, 0, 0],
    [0, 0, 0, 3, 0, 0, 0, 1, 0, 0, 0, 0, 2, 0],
    [2, 0, 0, 0, 0, 0, 3, 0, 0, 0, 1, 0, 0, 0],
    [0, 0, 1, 0, 2, 0, 0, 0, 0, 4, 0, 0, 0, 1],
    [0, 3, 0, 0, 0, 0, 1, 0, 0, 0, 0, 2, 0, 0],
    [0, 0, 0, 2, 0, 0, 0, 0, 3, 0, 0, 0, 1, 0],
    [1, 0, 0, 0, 0, 4, 0, 0, 0, 1, 0, 0, 0, 2],
    [0, 0, 3, 0, 0, 0, 0, 2, 0, 0, 0, 1, 0, 0],
    [0, 0, 0, 0, 1, 0, 0, 0, 0, 3, 0, 0, 2, 0],
    [2, 0, 0, 0, 0, 1, 0, 0, 4, 0, 0, 0, 0, 1],
    [0, 1, 0, 3, 0, 0, 0, 0, 0, 2, 0, 0, 0, 0],
    [0, 0, 0, 0, 2, 0, 1, 0, 0, 0, 3, 0, 0, 0]
]
# New cleaner code also accepts cells containing lists of trash objects.
# Each object's mass is measured in kilograms.
def makeWeightedGrid(numericGrid):
    return [
        [[{"mass": 1.0} for _ in range(amount)] for amount in row]
        for row in numericGrid
    ]


def gridWeight(grid):
    return sum(
        sum(piece["mass"] for piece in cell) if isinstance(cell, list) else cell
        for row in grid for cell in row
    )


#create cleaners tests

passed = 0
failed = 0

for row in range(len(beachGrid)):
    for col in range(len(beachGrid[row])):

        if beachGrid[row][col] == 2:
            continue

        cleaner = cleaners.createCleaner(row, col, 3, 10)

        expected = {
            "row": row,
            "col": col,
            "startRow": row,
            "startCol": col,
            "previousPosition": None,
            "visionRadius": 3,
            "maxCapacity": 10,
            "trashCollected": 0.0,
            "totalCollected": 0.0
        }

        if cleaner == expected:
            passed += 1
        else:
            failed += 1
print("Create cleaner test results")
print("Passed:", passed)
print("Failed:", failed)
print("-----------------------------------------\n")


cleaner1 = cleaners.createCleaner(
    startRow=2,
    startCol=0,
    visionRadius=3,
    maxCapacity=10
)
#isWalkable tests

passed = 0
failed = 0

for row in range(len(beachGrid)):
    for col in range(len(beachGrid[row])):

        expected = beachGrid[row][col] != 2
        actual = cleaners.isWalkable(row, col, beachGrid)

        if actual == expected:
            passed += 1
        else:
            failed += 1
            print(f"FAILED at ({row}, {col})")
print("Is walkable tests")
print("Tests passed:", passed)
print("Tests failed:", failed)
print("-----------------------------------------\n")
#find  closest trash tests

passed = 0
failed = 0

# Test every walkable cleaner position
for row in range(len(beachGrid)):
    for col in range(len(beachGrid[row])):

        if beachGrid[row][col] == 2:
            continue

        cleaner = cleaners.createCleaner(row, col, 3, 10)

        visibleTrash = [
            (r, c)
            for r in range(len(trashGrid))
            for c in range(len(trashGrid[r]))
            if trashGrid[r][c] > 0 and beachGrid[r][c] != 2
        ]

        actual = cleaners.findClosestTrash(cleaner, visibleTrash)

        # Independently calculate the shortest distance
        if visibleTrash:
            distances = [
                abs(row - r) + abs(col - c)
                for r, c in visibleTrash
            ]

            shortest = min(distances)
            expected = visibleTrash[distances.index(shortest)]
        else:
            expected = None

        if actual == expected:
            passed += 1
        else:
            failed += 1

# Empty list test
cleaner = cleaners.createCleaner(5, 5, 3, 10)

if cleaners.findClosestTrash(cleaner, []) is None:
    passed += 1
else:
    failed += 1

# Tie test: first equally close location should win
if cleaners.findClosestTrash(
    cleaner, [(5, 6), (6, 5)]
) == (5, 6):
    passed += 1
else:
    failed += 1
print("Find closest trash tests")
print("Passed:", passed)
print("Failed:", failed)
print("-----------------------------------------\n")

#move toward trash verification

passed = 0
failed = 0

for i in range(500):

    cleaner = cleaners.createCleaner(5, 5, 3, 10)

    target = (8, 8)

    oldRow = cleaner["row"]
    oldCol = cleaner["col"]

    oldDistance = (
        abs(oldRow - target[0]) +
        abs(oldCol - target[1])
    )

    cleaners.moveTowardTrash(cleaner, target, beachGrid)

    newRow = cleaner["row"]
    newCol = cleaner["col"]

    newDistance = (
        abs(newRow - target[0]) +
        abs(newCol - target[1])
    )

    movement = (
        abs(newRow - oldRow) +
        abs(newCol - oldCol)
    )

    if (movement == 1 and
        newDistance == oldDistance - 1 and
        beachGrid[newRow][newCol] != 2 and
        cleaner["previousPosition"] == (oldRow, oldCol)):

        passed += 1
    else:
        failed += 1
print("Move toward trash tests(all random function tests are capped at 500 runs)")
print("Passed:", passed)
print("Failed:", failed)
print("-----------------------------------------\n")
#move randomly verification
passed = 0
failed = 0

cleaner = cleaners.createCleaner(5, 5, 3, 10)

for i in range(500):

    oldPosition = (cleaner["row"], cleaner["col"])
    previous = cleaner["previousPosition"]

    # Determine all legal adjacent positions
    row, col = oldPosition

    adjacent = [
        (row - 1, col),
        (row + 1, col),
        (row, col - 1),
        (row, col + 1)
    ]

    legalMoves = [
        (r, c) for r, c in adjacent
        if 0 <= r < len(beachGrid)
        and 0 <= c < len(beachGrid[r])
        and beachGrid[r][c] != 2
    ]

    preferredMoves = [
        move for move in legalMoves
        if move != previous
    ]

    expectedMoves = preferredMoves if preferredMoves else legalMoves

    cleaners.moveRandomly(cleaner, beachGrid)

    newPosition = (cleaner["row"], cleaner["col"])

    if (newPosition in expectedMoves and
        cleaner["previousPosition"] == oldPosition):
        passed += 1
    else:
        failed += 1
print("Move Randomly tests(all random function tests are capped at 500 runs)")
print("Passed:", passed)
print("Failed:", failed)
print("-----------------------------------------\n")

#return to start tests

passed = 0
failed = 0

walkable = [
    (r, c)
    for r in range(len(beachGrid))
    for c in range(len(beachGrid[r]))
    if beachGrid[r][c] != 2
]

for i in range(500):

    start = random.choice(walkable)
    current = random.choice(walkable)

    cleaner = cleaners.createCleaner(start[0], start[1], 3, 10)
    cleaner["row"], cleaner["col"] = current

    oldDistance = (
        abs(current[0] - start[0]) +
        abs(current[1] - start[1])
    )

    cleaners.returnToStart(cleaner, beachGrid)

    newPosition = (cleaner["row"], cleaner["col"])

    newDistance = (
        abs(newPosition[0] - start[0]) +
        abs(newPosition[1] - start[1])
    )

    movement = (
        abs(newPosition[0] - current[0]) +
        abs(newPosition[1] - current[1])
    )

    if current == start:
        valid = newPosition == start
    else:
        valid = (
            movement == 1 and
            newDistance == oldDistance - 1 and
            beachGrid[newPosition[0]][newPosition[1]] != 2 and
            cleaner["previousPosition"] == current
        )

    if valid:
        passed += 1
    else:
        failed += 1
print("Move return to start tests(all random function tests are capped at 500 runs)")
print("Passed:", passed)
print("Failed:", failed)
print("-----------------------------------------\n")

#cleanerMovement tests
passed = 0
failed = 0

cleaner = cleaners.createCleaner(5, 5, 3, 10)

testTrashGrid = makeWeightedGrid(trashGrid)

startingTrash = gridWeight(testTrashGrid)

for i in range(500):

    oldPosition = (cleaner["row"], cleaner["col"])
    oldTotal = cleaner["totalCollected"]
    oldCarrying = cleaner["trashCollected"]

    cleaners.cleanerMovement(
        cleaner, beachGrid, testTrashGrid
    )

    newPosition = (cleaner["row"], cleaner["col"])

    movement = (
        abs(newPosition[0] - oldPosition[0]) +
        abs(newPosition[1] - oldPosition[1])
    )

    remainingTrash = gridWeight(testTrashGrid)

    valid = (
        movement <= 1
        and beachGrid[newPosition[0]][newPosition[1]] != 2
        and abs(remainingTrash + cleaner["totalCollected"] - startingTrash) < 1e-9
        and 0 <= cleaner["trashCollected"] <= cleaner["maxCapacity"]
        and cleaner["totalCollected"] >= oldTotal
        and all(
            all(piece["mass"] >= 0 for piece in cell) if isinstance(cell, list) else cell >= 0
            for row in testTrashGrid
            for cell in row
        )
    )

    # If full before moving, cleaner must return toward start
    if oldCarrying >= cleaner["maxCapacity"]:
        start = (cleaner["startRow"], cleaner["startCol"])

        oldDistance = (
            abs(oldPosition[0] - start[0]) +
            abs(oldPosition[1] - start[1])
        )

        newDistance = (
            abs(newPosition[0] - start[0]) +
            abs(newPosition[1] - start[1])
        )

        valid = valid and (
            newDistance < oldDistance or oldPosition == start
        )

        if newPosition == start:
            valid = valid and cleaner["trashCollected"] == 0

    if valid:
        passed += 1
    else:
        failed += 1

print("Cleaner movement tests(all random function tests are capped at 500 runs)")
print("Passed:", passed)
print("Failed:", failed)
print("-----------------------------------------\n")



#pickUpTrash tests (weight-based)
passed = 0
failed = 0

# Each scenario: (piece masses, initial bag weight, capacity, expected pickup, remaining masses)
scenarios = [
    ([4.0, 3.0, 5.0], 0.0, 10.0, 7.0, [5.0]),
    ([2.5, 1.25], 0.0, 10.0, 3.75, []),
    ([4.0, 3.0, 5.0], 6.0, 10.0, 4.0, [3.0, 5.0]),
    ([4.0, 3.0], 10.0, 10.0, 0.0, [4.0, 3.0]),
    ([11.0, 2.0], 0.0, 10.0, 2.0, [11.0]),
    ([], 0.0, 10.0, 0.0, []),
]

for masses, initialAmount, capacity, expectedPickup, expectedRemaining in scenarios:
    cleaner = cleaners.createCleaner(5, 5, 3, capacity)
    cleaner["trashCollected"] = initialAmount
    testTrashGrid = [[[] for _ in row] for row in beachGrid]
    testTrashGrid[5][5] = [{"mass": mass} for mass in masses]
    originalTotal = gridWeight(testTrashGrid)

    pickedWeight = cleaners.pickUpTrash(cleaner, testTrashGrid)
    remainingMasses = [piece["mass"] for piece in testTrashGrid[5][5]]

    valid = (
        abs(pickedWeight - expectedPickup) < 1e-9
        and abs(cleaner["trashCollected"] - (initialAmount + expectedPickup)) < 1e-9
        and abs(cleaner["totalCollected"] - expectedPickup) < 1e-9
        and remainingMasses == expectedRemaining
        and abs(gridWeight(testTrashGrid) + pickedWeight - originalTotal) < 1e-9
        and cleaner["trashCollected"] <= cleaner["maxCapacity"]
    )
    if valid:
        passed += 1
    else:
        failed += 1
        print("FAILED weighted pickup:", masses, "initial:", initialAmount)

print("Weighted trash pickup tests")
print("Passed:", passed)
print("Failed:", failed)
print("-----------------------------------------\n")

#checkTrashVision tests (weight-based)
passed = 0
failed = 0
weightedTrashGrid = makeWeightedGrid(trashGrid)
for row in range(len(beachGrid)):
    for col in range(len(beachGrid[row])):
        if not cleaners.isWalkable(row, col, beachGrid):
            continue
        for radius in [0, 1, 2, 3, 5, 10]:
            cleaner = cleaners.createCleaner(row, col, radius, 10.0)
            expected = [
                (r, c)
                for r in range(len(weightedTrashGrid))
                for c in range(len(weightedTrashGrid[r]))
                if abs(row - r) + abs(col - c) <= radius
                and len(weightedTrashGrid[r][c]) > 0
                and cleaners.isWalkable(r, c, beachGrid)
            ]
            actual = cleaners.checkTrashVision(cleaner, beachGrid, weightedTrashGrid)
            if actual == expected:
                passed += 1
            else:
                failed += 1
                print("FAILED weighted vision at:", (row, col), "radius:", radius)
print("Weighted trash vision tests")
print("Passed:", passed)
print("Failed:", failed)
print("-----------------------------------------\n")

# Test that a full cleaner follows a shortest route around ocean obstacles.
# The earlier return-to-start tests cover the original beach grid.
passed = 0
failed = 0
obstacleGrid = [
    [0, 2, 0, 0],
    [0, 2, 0, 0],
    [0, 0, 0, 0],
]
cleaner = cleaners.createCleaner(0, 0, 3, 10.0)
cleaner["row"], cleaner["col"] = (0, 2)
expectedFirstMove = (1, 2)  # The shortest path must go around the water.
cleaners.returnToStart(cleaner, obstacleGrid)
if (cleaner["row"], cleaner["col"]) == expectedFirstMove:
    passed += 1
else:
    failed += 1

# Verify that the cleaner unloads at its starting location.
cleaner = cleaners.createCleaner(5, 5, 3, 10.0)
cleaner["trashCollected"] = 10.0
cleaner["totalCollected"] = 15.0
emptyGrid = [[[] for _ in row] for row in beachGrid]
cleaners.cleanerMovement(cleaner, beachGrid, emptyGrid)
if cleaner["trashCollected"] == 0.0 and cleaner["totalCollected"] == 15.0:
    passed += 1
else:
    failed += 1

print("Shortest-path return and unloading tests")
print("Passed:", passed)
print("Failed:", failed)
print("-----------------------------------------\n")
