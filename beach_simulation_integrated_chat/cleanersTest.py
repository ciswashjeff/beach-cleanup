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
            "trashCollected": 0,
            "totalCollected": 0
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

#pick up trash tests
passed = 0
failed = 0

for row in range(len(beachGrid)):
    for col in range(len(beachGrid[row])):

        if beachGrid[row][col] == 2:
            continue

        for initialAmount in [0, 5, 9, 10]:

            cleaner = cleaners.createCleaner(row, col, 3, 10)
            cleaner["trashCollected"] = initialAmount

            # Copy grid to avoid changing original
            testTrashGrid = [r.copy() for r in trashGrid]

            originalTrash = testTrashGrid[row][col]

            expectedPickup = min(
                originalTrash,
                10 - initialAmount
            )

            cleaners.pickUpTrash(cleaner, testTrashGrid)

            valid = (
                testTrashGrid[row][col] == originalTrash - expectedPickup
                and cleaner["trashCollected"] == initialAmount + expectedPickup
                and cleaner["totalCollected"] == expectedPickup
                and cleaner["trashCollected"] <= 10
                and all(
                    testTrashGrid[r][c] == trashGrid[r][c]
                    for r in range(len(trashGrid))
                    for c in range(len(trashGrid[r]))
                    if (r, c) != (row, col)
                )
            )

            if valid:
                passed += 1
            else:
                failed += 1

print("Trash pickup tests")
print("Passed:", passed)
print("Failed:", failed)
print("-----------------------------------------\n")


#cleanerMovement tests
passed = 0
failed = 0

cleaner = cleaners.createCleaner(5, 5, 3, 10)

testTrashGrid = [row.copy() for row in trashGrid]

startingTrash = sum(sum(row) for row in testTrashGrid)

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

    remainingTrash = sum(sum(row) for row in testTrashGrid)

    valid = (
        movement <= 1
        and beachGrid[newPosition[0]][newPosition[1]] != 2
        and remainingTrash + cleaner["totalCollected"] == startingTrash
        and 0 <= cleaner["trashCollected"] <= cleaner["maxCapacity"]
        and cleaner["totalCollected"] >= oldTotal
        and all(
            amount >= 0
            for row in testTrashGrid
            for amount in row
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



#checkTrashVision tests



import cleaners

passed = 0
failed = 0

# Test every walkable starting position
for cleanerRow in range(len(beachGrid)):
    for cleanerCol in range(len(beachGrid[cleanerRow])):

        if not cleaners.isWalkable(cleanerRow, cleanerCol, beachGrid):
            continue

        # Test different vision radii
        for radius in [0, 1, 2, 3, 5, 10]:

            cleaner = cleaners.createCleaner(
                startRow=cleanerRow,
                startCol=cleanerCol,
                visionRadius=radius,
                maxCapacity=10
            )

            expected = []

            # Determine which trash tiles should be visible
            for row in range(len(trashGrid)):
                for col in range(len(trashGrid[row])):

                    distance = (
                        abs(cleanerRow - row) +
                        abs(cleanerCol - col)
                    )

                    if (distance <= radius and
                        trashGrid[row][col] > 0 and
                        beachGrid[row][col] != 2):

                        expected.append((row, col))

            # Call the actual function
            actual = cleaners.checkTrashVision(
                cleaner, beachGrid, trashGrid
            )

            # Compare actual and expected results
            if actual == expected:
                passed += 1
            else:
                failed += 1
                print("FAILED at:", cleanerRow, cleanerCol)
                print("Vision radius:", radius)
                print("Expected:", expected)
                print("Actual:", actual)
print("Trash vision test results")
print("Tests passed:", passed)
print("Tests failed:", failed)
print("-----------------------------------------\n")



#findClosestTrash tets





#moveTowardTrash tests



#moveRandomly tests





#return to start tests




#pickUpTrash tests