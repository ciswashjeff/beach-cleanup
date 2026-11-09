#first pass over

def makeBeach (gridSize) 
{
    beachGrid = [] 
    shore = gridSize * 0.6 
    
    for row from 0 to gridSize - 1 
    { 
        thisRow = [] 

        for col from 0 to gridSize – 1
        {
          if col < shore 
            { 
              thisRow.append("w")
            } 
                else 
                { 
                  thisRow.append("s")
                }
        } 
        beachGrid.append(thisRow) 
    }
    return beachGrid
}
 