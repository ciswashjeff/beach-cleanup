import random

# Adjustable illustrative material-volume ranges (cm^3).
PLASTIC_VOLUME_RANGE = (5.0, 50.0)
GLASS_VOLUME_RANGE = (10.0, 200.0)
# Solid material density (g/cm^3).
PLASTIC_DENSITY_RANGE = (0.90, 1.40)
GLASS_DENSITY_RANGE = (2.40, 2.60)
REFERENCE_DENSITY = 1.0  # g/cm^3
REFERENCE_VOLUME = 25.0  # cm^3

def movementFactor(piece):
    # Relative drag acceleration for geometrically similar compact objects.
    # Equal fluid speed, fluid density and drag coefficient assumed.
    # This is a relative multiplier, not a measured movement probability.
    return piece["densityFactor"] * (
        REFERENCE_VOLUME / piece["volume"]) ** (1.0 / 3.0)


# Material types
plastic = 0
glass = 1

# Depth states
free = 0
buried = 1

def trashInfo(material, depth):
    
    if material == plastic:
        vol = random.uniform(*PLASTIC_VOLUME_RANGE)
        minMass = vol * PLASTIC_DENSITY_RANGE[0] / 1000.0
        maxMass = vol * PLASTIC_DENSITY_RANGE[1] / 1000.0
        mas = random.uniform(minMass, maxMass)  # kg
        trashDict = {
            "material": "Plastic", # Material type
            "windResistance": 1, # Wind movement mult
            "waterResistance": 1, # Water movement mult
            "buoyancy": 0.5, # Chance to change grid layers
            "volume": vol, # Solid material volume (cm^3)
            "mass": mas, # Mass (kg)
            "density": (mas * 1000.0 / vol) # g/cm^3 (mass converted to grams)
        }

    elif material == glass:
        vol = random.uniform(*GLASS_VOLUME_RANGE)
        minMass = vol * GLASS_DENSITY_RANGE[0] / 1000.0
        maxMass = vol * GLASS_DENSITY_RANGE[1] / 1000.0
        mas = random.uniform(minMass, maxMass)  # kg
        trashDict = {
            "material": "Glass", # Material type
            "windResistance": 0.5, # Wind movement mult
            "waterResistance": 0.75, # Water movement mult
            "buoyancy": 1.5, # Chance to change grid layers
            "volume": vol, # Solid material volume (cm^3)
            "mass": mas, # Mass (kg)
            "density": (mas * 1000.0 / vol) # g/cm^3 (mass converted to grams)
        }

    # Buried trash has half the movement chance (multiply the movement by movementChanceMult when checking to do so)
    if depth == buried:
        trashDict["movementChanceMult"] = 0.5
    elif depth == free:
        trashDict["movementChanceMult"] = 1

    # Movement chance is based on a probability out of 30 (modifiable if we want more/less movement)
    trashDict["movementChanceDenom"] = 30
  
    trashDict["densityFactor"] = REFERENCE_DENSITY / trashDict["density"]
    return trashDict

# Test statements to run different combos of input types and formats

#trash = TrashInfo(Plastic, Free)
#print(trash)
#trash = TrashInfo(Glass, 0)
#print(trash)
#trash = TrashInfo(1, 1)
#print(trash)
#trash = TrashInfo(Plastic, 1)
#print(trash)
