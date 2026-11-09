
# Creates a new cleaner
def createCleaner(startRow, startCol, visionRadius, maxCapacity):

    cleaner = {
        "row": startRow,
        "col": startCol,
        "startRow": startRow,
        "startCol": startCol,
        "previousPosition": None,
        "visionRadius": visionRadius,
        "maxCapacity": maxCapacity,
        "trashCollected": 0,
        "totalCollected": 0
    }

    return cleaner


# Controls the overall movement and behavior of the cleaner
def cleanerMovement(cleaner, beach, blockedCells):

    # If cleaner is full, return to starting position
    if cleaner["trashCollected"] >= cleaner["maxCapacity"]:

        returnToStart(cleaner)

        # Unload trash upon reaching starting position
        if (cleaner["row"] == cleaner["startRow"] and
            cleaner["col"] == cleaner["startCol"]):

            cleaner["trashCollected"] = 0

        return

    # Check whether trash is within the cleaner's vision
    visibleTrash = checkTrashVision(cleaner, beach)

    # If trash is visible, move toward the closest piece
    if visibleTrash:

        targetTrash = findClosestTrash(cleaner, visibleTrash)

        moveTowardTrash(cleaner, targetTrash, beach, blockedCells)

    # Otherwise, move randomly
    else:

        moveRandomly(cleaner, beach, blockedCells)

    # Pick up trash if the cleaner is standing on it
    pickUpTrash(cleaner, beach)


# Checks for trash within the cleaner's vision radius
def checkTrashVision(cleaner, beach):

    visibleTrash = []

    rows = len(beach)
    cols = len(beach[0])

    for row in range(rows):
        for col in range(cols):

            # Calculate distance from cleaner to cell
            distance = abs(cleaner["row"] - row) + abs(cleaner["col"] - col)

            # Check whether cell is within vision radius
            if distance <= cleaner["visionRadius"]:

                if beach[row][col] > 0:

                    visibleTrash.append((row, col))

    return visibleTrash


# Finds the closest piece of visible trash
def findClosestTrash(cleaner, visibleTrash):

    closestTrash = None
    shortestDistance = float("inf")

    for trash in visibleTrash:

        distance = (abs(cleaner["row"] - trash[0]) +
                    abs(cleaner["col"] - trash[1]))

        if distance < shortestDistance:

            shortestDistance = distance
            closestTrash = trash

    return closestTrash


# Moves the cleaner toward the selected piece of trash
def moveTowardTrash(cleaner, targetTrash, beach, blockedCells):

    possibleMoves = []

    rows = len(beach)
    cols = len(beach[0])

    currentDistance = (
        abs(cleaner["row"] - targetTrash[0]) +
        abs(cleaner["col"] - targetTrash[1])
    )

    # Check all four adjacent cells
    adjacentCells = [
        (cleaner["row"] - 1, cleaner["col"]),  # Up
        (cleaner["row"] + 1, cleaner["col"]),  # Down
        (cleaner["row"], cleaner["col"] - 1),  # Left
        (cleaner["row"], cleaner["col"] + 1)   # Right
    ]

    for move in adjacentCells:

        row, col = move

        # Check grid boundaries
        if 0 <= row < rows and 0 <= col < cols:

            # Avoid blocked cells
            if move not in blockedCells:

                newDistance = (
                    abs(row - targetTrash[0]) +
                    abs(col - targetTrash[1])
                )

                # Only consider moves closer to the trash
                if newDistance < currentDistance:

                    possibleMoves.append(move)

    # Randomly select one of the available moves
    if possibleMoves:

        chosenMove = random.choice(possibleMoves)

        cleaner["previousPosition"] = (
            cleaner["row"], cleaner["col"]
        )

        cleaner["row"], cleaner["col"] = chosenMove


# Moves the cleaner randomly when no trash is visible
def moveRandomly(cleaner, beach, blockedCells):

    possibleMoves = []

    rows = len(beach)
    cols = len(beach[0])

    adjacentCells = [
        (cleaner["row"] - 1, cleaner["col"]),
        (cleaner["row"] + 1, cleaner["col"]),
        (cleaner["row"], cleaner["col"] - 1),
        (cleaner["row"], cleaner["col"] + 1)
    ]

    for move in adjacentCells:

        row, col = move

        # Check grid boundaries
        if 0 <= row < rows and 0 <= col < cols:

            # Avoid blocked cells and the previous position
            if move not in blockedCells and move != cleaner["previousPosition"]:

                possibleMoves.append(move)

    # Select a random available move
    if possibleMoves:

        chosenMove = random.choice(possibleMoves)

    else:

        chosenMove = (cleaner["row"], cleaner["col"])

    # Update cleaner's position
    cleaner["previousPosition"] = (
        cleaner["row"], cleaner["col"]
    )

    cleaner["row"], cleaner["col"] = chosenMove


# Returns the cleaner to its starting position
def returnToStart(cleaner):

    currentRow = cleaner["row"]
    currentCol = cleaner["col"]

    startRow = cleaner["startRow"]
    startCol = cleaner["startCol"]

    # Calculate the distance to the starting position
    rowDifference = startRow - currentRow
    colDifference = startCol - currentCol

    # Move one cell closer to the starting position
    if rowDifference != 0:

        cleaner["row"] += 1 if rowDifference > 0 else -1

    elif colDifference != 0:

        cleaner["col"] += 1 if colDifference > 0 else -1


# Picks up trash if the cleaner occupies a cell containing trash
def pickUpTrash(cleaner, beach):

    row = cleaner["row"]
    col = cleaner["col"]

    if beach[row][col] > 0:

        # Calculate remaining carrying capacity
        remainingCapacity = (
            cleaner["maxCapacity"] - cleaner["trashCollected"]
        )

        # Pick up as much trash as the cleaner can carry
        trashPickedUp = min(beach[row][col], remainingCapacity)

        # Remove collected trash from the beach
        beach[row][col] -= trashPickedUp

        # Update cleaner's collected trash
        cleaner["trashCollected"] += trashPickedUp

        cleaner["totalCollected"] += trashPickedUp
