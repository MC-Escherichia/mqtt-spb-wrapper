import abc
from dataclasses import dataclass, asdict
from typing import List
import sys
from unsbiobank.domain.udt import Plate, Tube

class Command(metaclass=abc.ABCMeta):
    pass

#writing events and commands having an event class (internal) and an external event class which specifies the topic (would be a class property) to publish to

@dataclass
class StoreResponse(Command):
    pass

@dataclass
class ImportCommand(Command):
    cmdid: str
    userid: str
    partition: str #so far we only know one partition per system
    plates: List[Plate] #plates will also have tube data within each one..
    #parameters: List[str] #for additional functional params
    
    #puts together formatted xml file using the class fields
    def toxml(self): #convert tube positions to px pya among other things in xml file
        #substitute for util''s to xml function?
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