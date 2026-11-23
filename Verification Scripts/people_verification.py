# ==========================================
# VERIFICATION TESTS
# ==========================================

# ==========================================
# Test 1: Add People
# ==========================================

print("\nTEST 1: ADD PEOPLE")

people.clear()
litter.clear()

addPeople(10, 20)

print("Expected number of people: 10")
print("Actual number of people:", len(people))

# Verify everyone is inside the grid
validPositions = True

for person in people:

    row, col = getPos(person)

    if row < 0 or row >= 20 or col < 0 or col >= 20:
        validPositions = False

print("All people inside grid:", validPositions)


# ==========================================
# Test 2: Get Position
# ==========================================

print("\nTEST 2: GET POSITION")

testPerson = {
    "row": 5,
    "col": 8,
    "previousPosition": None
}

print("Expected position: (5, 8)")
print("Actual position:", getPos(testPerson))


# ==========================================
# Test 3: Check Walkable
# ==========================================

print("\nTEST 3: CHECK WALKABLE")

beachGrid = [
    [0, 0, 0, 0, 0],
    [0, 0, 0, 0, 0],
    [0, 0, 2, 0, 0],
    [0, 0, 0, 0, 0],
    [0, 0, 0, 0, 0]
]

print("Sand cell (0,0):", isWalkable(0, 0, beachGrid))
print("Ocean cell (2,2):", isWalkable(2, 2, beachGrid))
print("Outside grid (-1,0):", isWalkable(-1, 0, beachGrid))

# Expected:
# Sand = True
# Ocean = False
# Outside grid = False


# ==========================================
# Test 4: Move Randomly
# ==========================================

print("\nTEST 4: MOVE RANDOMLY")

testPerson = {
    "row": 1,
    "col": 1,
    "previousPosition": None
}

print("Starting position:", getPos(testPerson))

moveRandomly(testPerson, beachGrid)

print("Ending position:", getPos(testPerson))

print("Previous position:", testPerson["previousPosition"])

# Verify person moved to an adjacent cell
rowDifference = abs(testPerson["row"] - 1)
colDifference = abs(testPerson["col"] - 1)

validMove = (rowDifference + colDifference == 1)

print("Valid movement:", validMove)

# ==========================================
# Test 5: Previous position
# ==========================================

print("\nTEST 5: PREVIOUS POSITION")

testPerson = {
    "row": 2,
    "col": 2,
    "previousPosition": (2, 3)
}

moveRandomly(testPerson, beachGrid)

print("Previous position:", (2, 3))
print("New position:", getPos(testPerson))

print("Avoided previous position:",
      getPos(testPerson) != (2, 3))

# ==========================================
# Test 6: Litter Generation
# ==========================================

print("\nTEST 6: LITTER GENERATION")

people.clear()
litter.clear()

# Add 100 people
addPeople(100, 20)

# Run litter generation
random.seed(42)

litterProb()

print("Number of people:", len(people))
print("Number of litter pieces:", len(litter))

# Verify litter has valid coordinates
validLitter = True

for trash in litter:

    row, col = getPos(trash)

    if row < 0 or row >= 20 or col < 0 or col >= 20:
        validLitter = False

print("All litter positions valid:", validLitter)


# ==========================================
# Test 7: Multiple Timesteps
# ==========================================

print("\nTEST 7: MULTIPLE TIMESTEPS")

people.clear()
litter.clear()

addPeople(50, 20)

for timestep in range(100):

    for person in people:

        moveRandomly(person, beachGrid)

    litterProb()

print("Expected timesteps: 100")
print("Completed timesteps: 100")

print("Final number of people:", len(people))
print("Final amount of litter:", len(litter))

print("\nALL TESTS COMPLETED")
