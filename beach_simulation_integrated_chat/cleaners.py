import random
from collections import deque
# Creates a new cleaner

cleaners = []


def createCleaner(numCleaners, startRow, startCol, visionRadius, terrainGrid=None, CAPACITY = 22.68):

    if terrainGrid is None:
        raise ValueError("terrainGrid is required")

    # Find all walkable cells
    walkableCells = []

    for row in range(len(terrainGrid)):
        for col in range(len(terrainGrid[row])):
            if isWalkable(row, col, terrainGrid):
                walkableCells.append((row, col))

    # Ensure enough valid spawning locations exist
    if numCleaners > len(walkableCells):
        raise ValueError("Not enough walkable cells")

    # Sort cells by distance from requested start
    walkableCells.sort(
        key=lambda cell: (
            abs(cell[0] - startRow) +
            abs(cell[1] - startCol)
        )
    )

    # Create each cleaner
    for i in range(numCleaners):

        row, col = walkableCells[i]

        cleaner = {
            "row": row,
            "col": col,
            "startRow": row,
            "startCol": col,
            "previousPosition": None,
            "visionRadius": visionRadius,
            "maxCapacity": 22.68,
            "trashCollected": 0.0,
            "totalCollected": 0.0
        }

        cleaners.append(cleaner)

    return cleaners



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
    # Empty bag if cleaner is already at its starting position
    if (cleaner["row"] == cleaner["startRow"] and
        cleaner["col"] == cleaner["startCol"]):

        cleaner["trashCollected"] = 0.0
    # A piece can be too heavy for the remaining space in a partially filled bag.
    # Once that happens, return to the starting position to unload.
    if cleaner.get("needsUnload", False) or cleaner["trashCollected"] >= cleaner["maxCapacity"]:
        if (cleaner["row"], cleaner["col"]) != (cleaner["startRow"], cleaner["startCol"]):
            returnToStart(cleaner, terrainGrid)
        if (cleaner["row"], cleaner["col"]) == (cleaner["startRow"], cleaner["startCol"]):
            cleaner["trashCollected"] = 0.0
            cleaner["needsUnload"] = False
        return

    # Pick up any trash already underneath the cleaner BEFORE attempting movement.
    pickUpTrash(cleaner, trashGrid)

    # If a collectible piece at this cell will not fit, go unload the bag.
    cell = trashGrid[cleaner["row"]][cleaner["col"]]
    remaining = cleaner["maxCapacity"] - cleaner["trashCollected"]
    if isinstance(cell, list):
        needs_room = any(remaining < piece["mass"] <= cleaner["maxCapacity"] for piece in cell)
    else:
        needs_room = cell > remaining and cleaner["trashCollected"] > 0

    if needs_room:
        cleaner["needsUnload"] = True
        return

    visibleTrash = checkTrashVision(cleaner, terrainGrid, trashGrid)
    if visibleTrash:
        targetTrash = findClosestTrash(cleaner, visibleTrash)
        moveTowardTrash(cleaner, targetTrash, terrainGrid)
    else:
        moveRandomly(cleaner, terrainGrid)

    # Pick up trash at the newly reached cell during the current timestep.
    # Pick up trash if the cleaner is standing on it
    pickUpTrash(cleaner, trashGrid)

    cell = trashGrid[cleaner["row"]][cleaner["col"]]
    remaining = cleaner["maxCapacity"] - cleaner["trashCollected"]
    if isinstance(cell, list):
        needs_room = any(remaining < piece["mass"] <= cleaner["maxCapacity"] for piece in cell)
    else:
        needs_room = cell > remaining and cleaner["trashCollected"] > 0
    if needs_room:
        cleaner["needsUnload"] = True


# Checks for trash within the cleaner's vision radius
def checkTrashVision(cleaner, terrainGrid, trashGrid):
    visibleTrash = []
    for row in range(len(trashGrid)):
        for col in range(len(trashGrid[row])):
            distance = abs(cleaner["row"] - row) + abs(cleaner["col"] - col)
            if distance > cleaner["visionRadius"] or not isWalkable(row, col, terrainGrid):
                continue

            cell = trashGrid[row][col]
            # Ignore pieces heavier than the maximum capacity of an empty bag.
            if isinstance(cell, list):
                has_collectible = any(piece["mass"] <= cleaner["maxCapacity"] for piece in cell)
            else:
                has_collectible = cell > 0
            if has_collectible:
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
    # BFS finds a route even when a water obstacle requires moving away first.
    start = (cleaner["row"], cleaner["col"])
    if start == targetTrash:
        return
    queue = deque([(start, [])])
    visited = {start}
    while queue:
        (row, col), path = queue.popleft()
        for nextPosition in [(row-1, col), (row+1, col), (row, col-1), (row, col+1)]:
            nextRow, nextCol = nextPosition
            if nextPosition in visited or not isWalkable(nextRow, nextCol, terrainGrid):
                continue
            visited.add(nextPosition)
            newPath = path + [nextPosition]
            if nextPosition == targetTrash:
                cleaner["previousPosition"] = start
                cleaner["row"], cleaner["col"] = newPath[0]
                return
            queue.append((nextPosition, newPath))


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
