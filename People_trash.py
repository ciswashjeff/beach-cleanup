import random

# Each person is represented by [x, y]
people = []

#Create litter
litter = []

#Changed people from being represented as a list to a dictionary
# to match cleaners
def addPeople(numPeople, gridSize):

    for i in range(numPeople):

        x = random.randint(0, gridSize - 1)
        y = random.randint(0, gridSize - 1)

        person = {
            "row": x,
            "col": y,
            "previousPosition": None
        }

        people.append(person)
        
        
def getPos(person):
    return person["row"], person["col"]



def litterProb():
    for person in people:
        x, y = getPos(person)
        #just a random number I set we can update it to be more accuarae
        #current prob source https://www.discovermagazine.com/why-do-people-feel-the-need-to-litter-44804
        #other potential source https://www.barrowga.org/DocumentCenter/View/116/Littering-Facts-PDF
        probability = 0.04

        # Check for nearby litter
        for trash in litter:
            trashX, trashY = getPos(trash)

            if abs(x - trashX) <= 1 and abs(y - trashY) <= 1:
                probability += 0.2
                break

        # Determine whether person drops litter
        if random.random() < probability:
            litter.append({"row": x, "col": y})
            

def isWalkable(row, col, terrainGrid):

    rows = len(terrainGrid)
    cols = len(terrainGrid[0])

    # Check grid boundaries
    if row < 0 or row >= rows:
        return False

    if col < 0 or col >= cols:
        return False

    # Ocean cells cannot be entered
    if terrainGrid[row][col] == 2:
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
        
        
