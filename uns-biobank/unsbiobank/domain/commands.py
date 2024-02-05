import abc
from dataclasses import dataclass, asdict
from typing import List
import sys
from unsbiobank.domain.udt import Plate, Tube

class Command(metaclass=abc.ABCMeta):
    pass

#writing events and commands having an event class (internal) and an external event class which specifies the topic (would be a class property) to publish to

@dataclass
class StoreResult(Command):
    pass

@dataclass
class ImportCommand(Command):
    cmdid: str
    userid: str
    partition: str
    plates: List[Plate]
    
    def toxml(self): #convert tube positions to px pya among other things in xml file
        #picks out platetype from plates
        #throws error if plate is empty
        
        pass

@dataclass
class ExportCommand(Command):
    pass

@dataclass
class PickCommand(Command):
    pass 

#command as an abstraction of the request/API from UNS
#