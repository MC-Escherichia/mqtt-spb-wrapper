from collections import namedtuple
from abc import abstractmethod, ABCMeta
from loguru import logger
import sys


Plate = namedtuple("Plate", "barcode tubes size") #size (2 types) repr type of plate
Tube = namedtuple("Tube", "barcode position size") #tubes is contained in a plate
Parameter = namedtuple("Parameter", "title value")