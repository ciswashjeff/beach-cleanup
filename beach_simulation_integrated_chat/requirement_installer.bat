@echo off
title Beach Cleanup Installation

ECHO Installing the Beach Cleanup Libraries...
PAUSE

python -m pip install requests
ECHO Installed Requests!

python -m pip install numpy
ECHO Installed Numpy!

python -m pip install matplotlib
ECHO Installed MatPlotLib!

python -m pip install pandas
ECHO Installed Pandas!
ECHO All done!
PAUSE