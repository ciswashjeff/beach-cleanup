beach-cleanup
=

Simulation of the litter cleanup of a hypothetical Virginia Beach

### Requirements (Requires Python > 3.6 – python -m pip install)
- requests
- numpy
- matplotlib
- pandas

Optionally, all can be installed using the provided requirement_installer.bat, though manually installing each requirement also works.

Whenever a parameter states '(by) default', that means the parameter is optionally changeable within the section titled 'USER-EDITABLE EXPERIMENT SETTINGS' at the top of its respective file.

### Grid
Our grid, along with being 50 tiles by 40 tiles in size by default, has three 'extra layers' of water tiles below the grid also by default, creating a 3D grid.
This grid has the capability of holding multiple objects upon one tile, including the two different trash types, people, and cleaners within it.
Objects can stack on each tile, and its icon grows in size the more items of a specific type are on each tile.

### Tile Types
Our grid has four tile types, as follows: Water, dry sand, wet sand, and grass.
Each tile type has its own movement factor, and the movement factors each modify the chance of trash moving when it has a chance.
Each tile's default movement factor is as follows:
Water has a 1.8 movement factor.
Dry sand has a 0.85 movement factor.
Wet sand has a 0.55 movement factor.
Dirt has a 0.45 movement factor.

### Trash
There are two types of trash in our simulation, being plastic and glass.
Both trash types have a variable volume and density contributing to their final weight.
Plastic is the easier to move material of the two, having no resistance to wind or water and having a lighter buoyancy, and smaller volume and density ranges (5.0 -> 50.0 cm^3, 0.90 -> 1.40 g/cm^3).
Glass has a resistance to wind and water, and has a heavier buoyancy, along with larger volume and density ranges (10.0 -> 200.0 cm^3, 2.40 -> 2.60 g/cm^3).

### Weather
Lorem Ipsum

### Cleaners
Lorem Ipsum

### Validation
Lorem Ipsum

### Recommendations
- Download Python from the Windows Store, or from [here](https://www.python.org/). Version 3.12 or above is recommended.
- The most recent version of Pandas is currently viewed as a security risk on Windows Smart App Control. As such, if it is blocked, it is recommended to use a non-Windows device if possible, or less recommended, install a prior Pandas version (ex. pip install pandas==3.1.1).
- The given .py files are expected to be processed and viewed through Command Prompt.
