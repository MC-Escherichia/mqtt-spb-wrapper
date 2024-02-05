from collections import namedtuple
from abc import abstractmethod, ABCMeta
from loguru import logger
import sys


Plate = namedtuple("Plate", "barcode tubes size")
Tube = namedtuple("Tube", "barcode position size") #tubes is a list of tube