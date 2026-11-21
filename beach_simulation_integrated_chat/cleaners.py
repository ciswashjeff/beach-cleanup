import random
from collections import deque
# Creates a new cleaner
def createCleaner(startRow, startCol, visionRadius, maxCapacity):

    cleaner = {
        "row": startRow,
        "col": startCol,
        "startRow": startRow,
        "startCol": startCol,
        "previousPosition": None,
        "visionRadius": visionRadius,

        "maxCapacity": maxCapacity,  # Maximum count of trash
        "trashCollected": 0.0,              # Current bag weight in kg
        "totalCollected": 0.0               # Lifetime weight collected in kg
    }

    return cleaner


# Checks if a cell can be walked on
def isWalkable(row, col, terrainGrid):

    rows = len(terrainGrid)
    cols = len(terrainGrid[0])

    # Check grid boundaries
    if row < 0 or row >= rows:
        return False

    if col < 0 or col >= cols:
        return False

    # Ocean cells cannot be entered
    if terrainGrid[row][col] in (2, "water"):
        return False

    return True


def cleanerMovement(cleaner, terrainGrid, trashGrid):

    # If cleaner is full, return to starting position
    if cleaner["trashCollected"] >= cleaner["maxCapacity"]:

        returnToStart(cleaner, terrainGrid)

        # Unload trash upon reaching starting position
        if (cleaner["row"] == cleaner["startRow"] and
            cleaner["col"] == cleaner["startCol"]):

            cleaner["trashCollected"] = 0.0

        return

    # Check whether trash is within the cleaner's vision
    visibleTrash = checkTrashVision(cleaner, terrainGrid, trashGrid)

    # If trash is visible, move toward the closest piece
    if visibleTrash:

        targetTrash = findClosestTrash(cleaner, visibleTrash)

        moveTowardTrash(cleaner, targetTrash, terrainGrid)

    # Otherwise, move randomly
    else:

        moveRandomly(cleaner, terrainGrid)

    # Pick up trash if the cleaner is standing on it
    pickUpTrash(cleaner, trashGrid)
# Checks for trash within the cleaner's vision radius
def checkTrashVision(cleaner, terrainGrid, trashGrid):

    visibleTrash = []

    rows = len(trashGrid)
    cols = len(trashGrid[0])

    for row in range(rows):
        for col in range(cols):

            distance = (
                abs(cleaner["row"] - row) +
                abs(cleaner["col"] - col)
            )

            if distance <= cleaner["visionRadius"]:

                # Only detect trash on walkable terrain
                if (len(trashGrid[row][col]) if isinstance(trashGrid[row][col], list)
                    else trashGrid[row][col]) > 0 and isWalkable(row, col, terrainGrid):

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
def moveTowardTrash(cleaner, targetTrash, terrainGrid):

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
        if isWalkable(row, col, terrainGrid):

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
        moveRandomly(cleaner, terrainGrid)


# Moves the cleaner randomly when no trash is visible
def moveRandomly(cleaner, terrainGrid):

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
        if isWalkable(moveRow, moveCol, terrainGrid):

            # Avoid immediately returning to previous position
            if move != cleaner["previousPosition"]:

                possibleMoves.append(move)

    # If all available moves are the previous position, allow it
    if not possibleMoves:

        for move in adjacentCells:

            moveRow, moveCol = move

            if isWalkable(moveRow, moveCol, terrainGrid):

                possibleMoves.append(move)

    # Select a random available move
    if possibleMoves:

        chosenMove = random.choice(possibleMoves)

        cleaner["previousPosition"] = (row, col)

        cleaner["row"], cleaner["col"] = chosenMove


# Returns the cleaner to its starting position
# using the shortest available walkable path.
def returnToStart(cleaner, terrainGrid):

    currentPosition = (cleaner["row"], cleaner["col"])
    startPosition = (cleaner["startRow"], cleaner["startCol"])

    # Already at starting position
    if currentPosition == startPosition:
        return

    # Queue stores positions and paths to reach them
    queue = deque([(currentPosition, [])])

    # Track visited cells to prevent loops
    visited = {currentPosition}

    while queue:

        position, path = queue.popleft()
        row, col = position

        # Check four adjacent cells
        adjacentCells = [
            (row - 1, col),
            (row + 1, col),
            (row, col - 1),
            (row, col + 1)
        ]

        for nextPosition in adjacentCells:

            nextRow, nextCol = nextPosition

            # Skip ocean and out-of-bounds cells
            if not isWalkable(nextRow, nextCol, terrainGrid):
                continue

            # Skip previously visited cells
            if nextPosition in visited:
                continue

            visited.add(nextPosition)

            newPath = path + [nextPosition]

            # Found the starting position
            if nextPosition == startPosition:

                # Move only one cell per timestep
                nextMove = newPath[0]

                cleaner["previousPosition"] = currentPosition

                cleaner["row"], cleaner["col"] = nextMove

                return

            queue.append((nextPosition, newPath))

    # No valid path to the starting position
    # Cleaner remains in its current location
    return




# Picks up trash if the cleaner occupies a cell containing trash

def pickUpTrash(cleaner, trashGrid):
    row = cleaner["row"]
    col = cleaner["col"]
    cell = trashGrid[row][col]
    # Calculate remaining carrying capacity in kg.
    remainingCapacity = max(
        0,
        cleaner["maxCapacity"] - cleaner["trashCollected"]
    )
    # Track the total mass collected during this pickup.
    pickedWeight = 0.0
    if isinstance(cell, list):
        # Track which pieces should remain in the cell.
        remainingTrash = []
        for piece in cell:
            # Retrieve the physical mass of this piece.
            pieceWeight = piece["mass"]
            # Check whether the cleaner can carry this piece.
            if pieceWeight <= remainingCapacity:
                # Record the mass actually collected.
                pickedWeight += pieceWeight
                # Reduce available carrying capacity.
                remainingCapacity -= pieceWeight
            else:
                # Leave pieces that cannot fit in the cleaner's bag.
                remainingTrash.append(piece)
        # Update the original cell without replacing the list.
        cell[:] = remainingTrash
    else:
        # Preserve compatibility with older numeric trash grids.
        # Here each numeric unit is assumed to represent 1 kg.
        pickedWeight = min(cell, remainingCapacity)
        trashGrid[row][col] -= pickedWeight
    # Store the actual mass collected, not the number of pieces.
    cleaner["trashCollected"] += pickedWeight
    # Lifetime total is never reset when the cleaner unloads.
    cleaner["totalCollected"] += pickedWeight
    return pickedWeight
    """
    Pick up trash without exceeding the cleaner's carrying capacity.

    MODIFIED:
    The previous function counted the number of trash pieces
    collected instead of their combined mass.

    The updated function:
    1. Calculates the remaining capacity in kg.
    2. Checks the mass of each piece of trash.
    3. Collects only pieces that fit.
    4. Removes collected pieces from the grid.
    5. Records the actual mass collected.
    """
