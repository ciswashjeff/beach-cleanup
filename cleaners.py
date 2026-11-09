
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


# Checks if a cell can be walked on
def isWalkable(row, col, beach):

    rows = len(beach)
    cols = len(beach[0])

    # Check grid boundaries
    if row < 0 or row >= rows:
        return False

    if col < 0 or col >= cols:
        return False

    # Ocean cells cannot be entered
    if beach[row][col] == 2:
        return False

    return True


# Controls the overall movement and behavior of the cleaner
def cleanerMovement(cleaner, beach, trash):

    # If cleaner is full, return to starting position
    if cleaner["trashCollected"] >= cleaner["maxCapacity"]:

        returnToStart(cleaner, beach)

        # Unload trash upon reaching starting position
        if (cleaner["row"] == cleaner["startRow"] and
            cleaner["col"] == cleaner["startCol"]):

            cleaner["trashCollected"] = 0

        return

    # Check whether trash is within the cleaner's vision
    visibleTrash = checkTrashVision(cleaner, beach, trash)

    # If trash is visible, move toward the closest piece
    if visibleTrash:

        targetTrash = findClosestTrash(cleaner, visibleTrash)

        moveTowardTrash(cleaner, targetTrash, beach)

    # Otherwise, move randomly
    else:

        moveRandomly(cleaner, beach)

    # Pick up trash if the cleaner is standing on it
    pickUpTrash(cleaner, trash)


# Checks for trash within the cleaner's vision radius
# Checks for trash within the cleaner's vision radius
def checkTrashVision(cleaner, beach, trash):

    visibleTrash = []

    rows = len(trash)
    cols = len(trash[0])

    for row in range(rows):
        for col in range(cols):

            distance = (
                abs(cleaner["row"] - row) +
                abs(cleaner["col"] - col)
            )

            if distance <= cleaner["visionRadius"]:

                # Only detect trash on walkable terrain
                if trash[row][col] > 0 and isWalkable(row, col, beach):

                    visibleTrash.append((row, col))

    return visibleTrash


# Finds the closest piece of visible trash
def findClosestTrash(cleaner, visibleTrash):

    closestTrash = None
    shortestDistance = float("inf")

    for trashLocation in visibleTrash:

        distance = (
            abs(cleaner["row"] - trashLocation[0]) +
            abs(cleaner["col"] - trashLocation[1])
        )

        if distance < shortestDistance:

            shortestDistance = distance
            closestTrash = trashLocation

    return closestTrash


# Moves the cleaner toward the selected piece of trash
def moveTowardTrash(cleaner, targetTrash, beach):

    possibleMoves = []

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

        # Check whether the cell is walkable
        if isWalkable(row, col, beach):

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
        
    # If no move gets the cleaner closer, move randomly
    else:
        moveRandomly(cleaner, beach)


# Moves the cleaner randomly when no trash is visible
def moveRandomly(cleaner, beach):

    possibleMoves = []

    row = cleaner["row"]
    col = cleaner["col"]

    adjacentCells = [
        (row - 1, col),
        (row + 1, col),
        (row, col - 1),
        (row, col + 1)
    ]

    for move in adjacentCells:

        moveRow, moveCol = move

        # Check whether the cell is walkable
        if isWalkable(moveRow, moveCol, beach):

            # Avoid immediately returning to previous position
            if move != cleaner["previousPosition"]:

                possibleMoves.append(move)

    # If all available moves are the previous position, allow it
    if not possibleMoves:

        for move in adjacentCells:

            moveRow, moveCol = move

            if isWalkable(moveRow, moveCol, beach):

                possibleMoves.append(move)

    # Select a random available move
    if possibleMoves:

        chosenMove = random.choice(possibleMoves)

        cleaner["previousPosition"] = (row, col)

        cleaner["row"], cleaner["col"] = chosenMove


# Returns the cleaner to its starting position
def returnToStart(cleaner, beach):

    currentPosition = (
        cleaner["row"],
        cleaner["col"]
    )

    startPosition = (
        cleaner["startRow"],
        cleaner["startCol"]
    )

    # Check if cleaner is already at starting position
    if currentPosition == startPosition:
        return

    # Calculate distance to starting position
    currentDistance = (
        abs(cleaner["row"] - startPosition[0]) +
        abs(cleaner["col"] - startPosition[1])
    )

    possibleMoves = []

    adjacentCells = [
        (cleaner["row"] - 1, cleaner["col"]),
        (cleaner["row"] + 1, cleaner["col"]),
        (cleaner["row"], cleaner["col"] - 1),
        (cleaner["row"], cleaner["col"] + 1)
    ]

    for move in adjacentCells:

        row, col = move

        if isWalkable(row, col, beach):

            newDistance = (
                abs(row - startPosition[0]) +
                abs(col - startPosition[1])
            )

            if newDistance < currentDistance:

                possibleMoves.append(move)

    if possibleMoves:

        chosenMove = random.choice(possibleMoves)

        cleaner["previousPosition"] = currentPosition

        cleaner["row"], cleaner["col"] = chosenMove


# Picks up trash if the cleaner occupies a cell containing trash
def pickUpTrash(cleaner, trash):

    row = cleaner["row"]
    col = cleaner["col"]

    # Check whether trash is in the current cell
    if trash[row][col] > 0:

        # Calculate remaining carrying capacity
        remainingCapacity = (
            cleaner["maxCapacity"] - cleaner["trashCollected"]
        )

        # Pick up as much trash as the cleaner can carry
        trashPickedUp = min(
            trash[row][col],
            remainingCapacity
        )

        # Remove collected trash from the trash grid
        trash[row][col] -= trashPickedUp

        # Update cleaner's collected trash
        cleaner["trashCollected"] += trashPickedUp

        cleaner["totalCollected"] += trashPickedUp
