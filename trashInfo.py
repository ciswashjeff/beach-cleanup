# WORK IN PROGRESS - I'll get the specific values for the types down later, feel free to change these as wished


import random

# Material types
Plastic = 0
Glass = 1

# Depth states
Free = 0
Buried = 1

def TrashInfo(material, depth):
    
    

    if material == Plastic:
        vol = random.randrange(1,5)         # Temp/modifiable ranges, experimenting here
        mas = random.randrange(1,8)        # generating the range of weights/vol for trash type
        trashDict = {
            "material": "Plastic", # Material type
            "windResistance": 1, # Wind movement mult
            "waterResistance": 1, # Water movement mult
            "buoyancy": 0.5, # Chance to change grid layers
            "volume": vol, # Volume of the material, generated randomly
            "mass": mas, # Weight of the material, generated randomly
            "density": (mas/vol) # The density of the material, calculated from M and V
        }

    elif material == Glass:
        vol = random.randrange(1,5)         # Temp/modifiable ranges, experimenting here
        mas = random.randrange(2,10)        # generating the range of weights/vol for trash type
        trashDict = {
            "material": "Glass", # Material type
            "windResistance": 0.5, # Wind movement mult
            "waterResistance": 0.75, # Water movement mult
            "buoyancy": 1.5, # Chance to change grid layers
            "volume": vol, # Volume of the material, generated randomly
            "mass": mas, # Weight of the material, generated randomly
            "density": (mas/vol) # The density of the material, calculated from M and V
        }

    # Buried trash has half the movement chance (multiply the movement by movementChanceMult when checking to do so)
    if depth == Buried:
        trashDict["movementChanceMult"] = 0.5
    elif depth == Free:
        trashDict["movementChanceMult"] = 1

    # Movement chance is based on a probability out of 30 (modifiable if we want more/less movement)
    trashDict["movementChanceDenom"] = 30
  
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
