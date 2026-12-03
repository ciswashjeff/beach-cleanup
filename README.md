beach-cleanup
=

Simulation of the litter cleanup of a hypothetical Florida Beach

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
The weather is simulated via a set of Markov chains. These events were based off of a weather API from our chosen setting (Virginia Key, Florida). The first chain selects one of four possible weather statuses: rainy, windy, tropical (as in, a tropical storm), and sunny. 

The weekly weather is sampled once per week (in this instance, it is 168 hours), and its matching hourly Markov chain selects the current hourly type each simulated hour. From there, a set of conditional ***hourly*** Markov chains (one per type) generate the hourly conditions and their severity, yet the weekly chain is preferred probability-wise. 

The rain and wind severity amounts are computed based on the historical hourly measurements and are _not_ meant to represent the entire week's severity levels.

### Cleaners
Cleaners, in this case, are defined as simulations of people who clean the beach once per month. They work for 15 minutes when they do work, using a starting location and moving accordingly if the cells of the grid are walkable, and will not clean in rain.

### People
People are defined similarly to cleaners - mobile units acting as simulations of people, moving across walkable tiles and avoiding looping back on their previous positions unless needed. People, compared to cleaners, are always present and act as a way for trash to enter the grid via littering.

### Validation
This data is validated using various research articles pertaining to beaches, litter sizes, litter habits, and other data sources relating to our research. Links to the articles can be found in the functions' comments.

### Recommendations
- Download Python from the Windows Store, or from [here](https://www.python.org/). Version 3.12 or above is recommended.
- The given .py files are expected to be processed and viewed through Command Prompt.
