import random

# Each person is represented by [x, y]
people = []

#Create litter
litter = []

#Changed people from being represented as a list to a dictionary
# to match cleaners
def addPeople(numPeople, gridSize, terrainGrid=None):

    for i in range(numPeople):

        # MODIFIED: accepts the existing rectangular terrain grid; do not
        # initialize people in ocean tiles. Retains old square-grid behavior.
        if terrainGrid is not None:
            valid = [(r, c) for r, line in enumerate(terrainGrid)
                     for c in range(len(line)) if isWalkable(r, c, terrainGrid)]
            if not valid:
                raise ValueError("No walkable cells for people")
            x, y = random.choice(valid)
        else:
            x = random.randint(0, gridSize - 1)
            y = random.randint(0, gridSize - 1)

        person = {
            "row": x,
            "col": y,
            "previousPosition": None,
            "hasLittered": False 
        }

        people.append(person)
        
        
def getPos(person):
    return person["row"], person["col"]



def litterProb(trashGrid=None):
    for person in people:
        if person["hasLittered"]:
            continue
        x, y = getPos(person)
        #just a random number I set we can update it to be more accuarae
        #current prob source https://www.discovermagazine.com/why-do-people-feel-the-need-to-litter-44804
        #other potential source https://www.barrowga.org/DocumentCenter/View/116/Littering-Facts-PDF
        probability = 0.04

        # Check for nearby litter
        # MODIFIED: use the real trash grid when provided, so previously
        # deposited and transported litter affects the nearby-trash effect.
        if trashGrid is not None:
            nearby = any(trashGrid[r][c] for r in range(max(0, x - 1),
                min(len(trashGrid), x + 2)) for c in range(max(0, y - 1),
                min(len(trashGrid[r]), y + 2)))
        else:
            nearby = any(abs(x - trash["row"]) <= 1 and
                         abs(y - trash["col"]) <= 1 for trash in litter)
        if nearby:
           #http://web.simmons.edu/~turnerg/alternative/CraftingNormativeMessages
           #other potential bosted prob source:https://papers.tinbergen.nl/12061.pdf
            probability += 0.2

        # Determine whether person drops litter
        if random.random() < probability:
            litter.append({"row": x, "col": y})
            person["hasLittered"] = True
            # Preserve return data for main.py to convert each new litter
            # event into a full trashInfo dictionary, not a bare coordinate.

            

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
    
    
# Added from cleaners by RJ
def moveRandomly(people, terrainGrid):

    possibleMoves = []

    row = people["row"]
    col = people["col"]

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
            if move != people["previousPosition"]:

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

        people["previousPosition"] = (row, col)

        people["row"], people["col"] = chosenMove
        
        