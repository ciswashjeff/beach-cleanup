
import random

# Each person is represented by [x, y]
people = []

def addPeople(numPeople, gridSize):
    for i in range(numPeople):
        x = random.randint(0, gridSize - 1)
        y = random.randint(0, gridSize - 1)

        people.append([x, y])


def getPos(person):
    return person[0], person[1]

#not needed, can just use the moveRandomly function
'''
def movePeople(gridSize):
    for person in people:
        x, y = getPos(person)

        # Move between -1 and 1 cells in each direction
        x += random.randint(-1, 1)
        y += random.randint(-1, 1)

        # Keep people inside the grid
        #could change to have peole leave grid
        x = max(0, min(x, gridSize - 1))
        y = max(0, min(y, gridSize - 1))

        person[0] = x
        person[1] = y

'''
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
            litter.append([x, y])
