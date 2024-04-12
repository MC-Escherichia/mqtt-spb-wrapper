import abc
from dataclasses import dataclass, asdict
from typing import List
import sys
from unsbiobank.domain.udt import Plate, Tube,  Parameter
from unsbiobank.domain import util
import datetime
from icecream import ic
import json

class Command(metaclass=abc.ABCMeta):
    pass

#writing events and commands having an event class (internal) and an external event class which specifies the topic (would be a class property) to publish to

# @dataclass
# class StoreResponse(Command):
#     pass

@dataclass
class ImportCommand(Command):
    cmdid: str
    userid: str #do we need a new ID primarily for this project?
    partition: str #so far we only know one partition per system
    transferstation: str
    plates: List[Plate] #plates will also have tube data within each one..
    #parameters: List[str] #for additional functional params
    #barcode: str
    
    #puts together formatted xml file using the class fields
    def toxml(self): #convert tube positions to px pya among other things in xml file
        json_data = {"STXRequest": {
                            "Command": {
                                "ID": self.cmdid,
                                "Cmd": "StorePlate",
                                "User": "jason.cariaga",
                                "Partition": self.partition,
                                "Transferstation": self.transferstation
                            }
                        }
                     }
        #adding in plates:
        for plate in self.plates:
            #make tube position json before setting up new plate json
            tube_json = [tube.position for tube in plate.tubes]
            
            json_data["STXRequest"]["Plates"] = {
                                "PltBCR": plate.barcode,   #TODO needs work as barcode solution still TBD either use this or PltUID
                                "PltTPos": tube_json,
                                "PltType": plate.size
                            }
        #picks out platetype from plates
        #throws error if plate is empty
        ic(json_data)
        return util.json_to_xml(json.dumps(json_data))

    #maps a plate's size to a specific type
    def size_to_type(self, plate):
        ic(plate.size)
        #if plate size matches a type, reiterate which partition it will go to by the size. return self
        return self

@dataclass
class ExportCommand(Command):
    cmdid: str #uses timestamp to create unique iding of command sent
    userid: str
    transferstation: str
    #plates: List[Plate] #plates will also have tube data within each one..
    parameters: List[str]=None #assuming 
    barcode: str=None #barcode of plate being extracted
    
    def toxml(self): #convert tube positions to px pya among other things in xml file
        json_data = {"STXRequest": {
                            "Command": {
                                "ID": self.cmdid,
                                "Cmd": "RetrievePlate",
                                "User": "jason.cariaga",
                                "Transferstation": self.transferstation
                            }
                        }
                     }
        if self.parameters != None:
            json_data['STXRequest']['Command']['Parameters'] = self.parameters
        if self.barcode != None:
            json_data['STXRequest']['Plates'] = {"PltBCR": self.barcode}
        ic(json_data)
        return util.json_to_xml(json.dumps(json_data))
    
    
    

@dataclass
class PickCommand(Command):
    cmdid: str #uses timestamp to create unique iding of command sent
    userid: str
    partition: str=None #optional
    parameters: List[str]=None
    tubes: List[str] = None #for pick tubes will need to be a customized list of json
        
    def toxml(self): #convert tube positions to px pya among other things in xml file
        json_data = {"STXRequest": {
                            "Command": {
                                "ID": self.cmdid,
                                "Cmd": "PickTubes",
                                "User": "jason.cariaga"
                            }
                            
                        }
                     }
        if self.parameters != None:
            json_data['STXRequest']['Command']['Parameters'] = self.parameters
        json_data['STXRequest']["Tubes"] = self.tubes
        
        ic(json_data)
        return util.json_to_xml(json.dumps(json_data))

#command as an abstraction of the request/API from UNS
#