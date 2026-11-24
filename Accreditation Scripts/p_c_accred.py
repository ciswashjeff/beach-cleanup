"""Short live accreditation test. No new functions defined here.
Place beside your current People_trash.py and cleaners.py.
Requires: pip install matplotlib
"""
import random
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.patches import Rectangle
import People_trash
import cleaners

STEPS = 10
DELAY = 1.0  # seconds per step
NUM_PEOPLE = 3
NUM_CLEANERS = 1
CARRY_CLEANERS = 5
# 0 = beach, 2 = water. Change the water position if needed.
terrainGrid = [
    [0, 0, 0, 0, 0, 2, 0, 0],
    [0, 2, 0, 0, 0, 2, 0, 0],
    [0, 0, 2, 0, 0, 2, 0, 0],
    [0, 0, 2, 0, 0, 0, 2, 0],
    [0, 0, 2, 0, 0, 0, 0, 0],
    [0, 0, 0, 2, 0, 0, 0, 0],
    [0, 0, 0, 0, 0, 0, 2, 0],
    [0, 0, 0, 2, 0, 0, 0, 0],
]


random.seed(12)
trashGrid = [[[] for col in row] for row in terrainGrid]

# Preexisting trash: put it on the actual grid BEFORE the animation.

trashGrid[0][4].append({"mass": 2.0})
trashGrid[1][3].append({"mass": 1.5})
trashGrid[3][1].append({"mass": 2.0})
trashGrid[4][0].append({"mass": 2.5})
trashGrid[5][4].append({"mass": 2.0})
trashGrid[6][5].append({"mass": 1.5})
trashGrid[7][7].append({"mass": 2.0})
trashGrid[4][2].append({"mass": 2.5})
trashGrid[0][1].append({"mass": 2.0})
trashGrid[1][2].append({"mass": 1.5})
trashGrid[2][1].append({"mass": 2.0})
trashGrid[3][0].append({"mass": 2.5})
trashGrid[4][0].append({"mass": 2.0})
trashGrid[5][3].append({"mass": 1.5})
trashGrid[6][1].append({"mass": 2.0})
trashGrid[7][2].append({"mass": 2.5})

# Reset the global lists before beginning a new test.
People_trash.people.clear()
People_trash.litter.clear()
cleaners.cleaners.clear()

# Use the creation functions from your ORIGINAL modules.
People_trash.addPeople(NUM_PEOPLE, len(terrainGrid), terrainGrid=terrainGrid)
cleaners.createCleaner(NUM_CLEANERS, 0, 2, 5, 5, terrainGrid=terrainGrid)

# Accreditation counters.
initialTrash = sum(piece["mass"] for row in trashGrid for cell in row for piece in cell)
newTrash = 0
peopleMoved = False
cleanersMoved = False
peopleDropped = False
cleanersPickedUp = False

plt.ion()
fig, ax = plt.subplots(figsize=(7, 7))
fig.subplots_adjust(bottom=0.16)

# Includes Step 0, so preexisting trash is visible before anything moves.
for step in range(STEPS + 1):
    if step > 0:
        # Move people using their existing movement function.
        for person in People_trash.people:
            oldPosition = (person["row"], person["col"])
            People_trash.moveRandomly(person, terrainGrid)
            if (person["row"], person["col"]) != oldPosition:
                peopleMoved = True

        # Generate litter using the normal probability (not forced).
        oldLitterCount = len(People_trash.litter)
        People_trash.litterProb(trashGrid)
        for litter in People_trash.litter[oldLitterCount:]:
            trashGrid[litter["row"]][litter["col"]].append({"mass": 2.0})
            newTrash += 2.0
            peopleDropped = True

        # Move cleaners and let them pick up litter using the existing controller.
        beforeCollection = sum(c["totalCollected"] for c in cleaners.cleaners)
        for cleaner in cleaners.cleaners:
            oldPosition = (cleaner["row"], cleaner["col"])
            cleaners.cleanerMovement(cleaner, terrainGrid, trashGrid)
            if (cleaner["row"], cleaner["col"]) != oldPosition:
                cleanersMoved = True
        afterCollection = sum(c["totalCollected"] for c in cleaners.cleaners)
        if afterCollection > beforeCollection:
            cleanersPickedUp = True

    # Show terrain and all current agents/trash each step.
    ax.clear()
    ax.imshow(terrainGrid, cmap=ListedColormap(["#EBCB87", "#60A5FA"]), vmin=0, vmax=2)
    # Hide the axis gridlines and draw a dark outline around each cell.
    ax.grid(False)
    ax.set_xticks([])
    ax.set_yticks([])
    for row in range(len(terrainGrid)):
        for col in range(len(terrainGrid[row])):
            ax.add_patch(Rectangle((col - 0.5, row - 0.5), 1, 1,
                                   fill=False, edgecolor="black", linewidth=1.2))


    # Display all trash on the entire grid
    for row in range(len(trashGrid)):
        for col in range(len(trashGrid[row])):
            if trashGrid[row][col]:
                ax.text(
                    col,
                    row - 0.25,
                    f"T{len(trashGrid[row][col])}",
                    ha="center",
                    va="center",
                    color="red",
                    fontweight="bold"
                )

    for i, person in enumerate(People_trash.people):
        ax.text(person["col"], person["row"] + 0.12, f"P{i+1}",
                ha="center", va="center", color="green", fontweight="bold")
    # Keep each cleaner's starting/unloading position visible throughout.
    # Draw these before the cleaners so the moving agent stays on top.
    for i, cleaner in enumerate(cleaners.cleaners):
        ax.text(cleaner["startCol"] - 0.29, cleaner["startRow"] - 0.30,
                f"S{i+1}", ha="center", va="center", fontsize=9,
                fontweight="bold", color="white",
                bbox=dict(boxstyle="round,pad=0.12", facecolor="#D97706", edgecolor="black"))
    for i, cleaner in enumerate(cleaners.cleaners):
        ax.text(cleaner["col"], cleaner["row"] - 0.12, f"C{i+1}",
                ha="center", va="center", color="purple", fontweight="bold")

    collected = sum(c["totalCollected"] for c in cleaners.cleaners)
    remaining = sum(piece["mass"] for row in trashGrid for cell in row for piece in cell)
    held = sum(c["trashCollected"] for c in cleaners.cleaners)
    ax.set_title(f"Beach Accreditation — Step {step}/{STEPS}")
    fig.suptitle(
        f"Starting trash: {initialTrash:g} kg  |  Dropped by people: {newTrash:g} kg\n"
        f"Total cleaned: {collected:g} kg  |  Held by cleaners: {held:g} kg\n"
        f"Trash still on beach: {remaining:g} kg",
        fontsize=11, y=0.99
    )
    plt.pause(DELAY)

# Report what was actually observed during this run.
plt.ioff()
plt.show()

print(f"Dropped by people: {newTrash:g} kg")
print(f"Total cleaned: {collected:g} kg")
print(f"Currently held by cleaners: {held:g} kg")
print(f"Still on beach: {remaining:g} kg")
print("Trash conserved:", abs(initialTrash + newTrash - collected - remaining) < 1e-8)

