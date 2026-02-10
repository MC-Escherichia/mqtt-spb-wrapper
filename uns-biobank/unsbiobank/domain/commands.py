import abc
from dataclasses import dataclass, asdict
from typing import List
import sys
from unsbiobank.domain.udt import Plate, Tube,  Parameter
from unsbiobank.domain import util
import datetime
from icecream import ic
import json
from loguru import logger

class Command(metaclass=abc.ABCMeta):
    pass

# writing events and commands having an event class (internal) and 
# an external event class which specifies the topic (would be a class property) to publish to

@dataclass
class ImportCommand(Command):
    cmdid: str
    userid: str #do we need a new ID primarily for this project?
    partition: str #so far we only know one partition per system
    transferstation: str
    plate: Plate #plates will also have tube data within each one..
    biobankid: str=None #use it to figure out which hostname to send to by using tube size of the plate

    parameters: List[str]=None #for additional functional params
    #barcode: str
    
    #puts together formatted xml file using the class fields
    def toxml(self): #convert tube positions to px pya among other things in xml file
        """
        Converts the command to an XML string for API communication.
        """
        if self.biobankid == 3:
            logger.error("Incorrect plate type size specified. This should not happen")
            #TODO for incorrect platetypes, we should make a custom error response from our side to UNS
            return
        
        json_data = {"STXRequest": {
                            "Command": {
                                "ID": self.cmdid,
                                "Cmd": "StorePlate",
                                "User": self.userid,
                                "Partition": self.partition,
                                "Transferstation": self.transferstation
                            }
                        }
                     }

        #for multiple plates in a command!!
        #for plate in self.plates:
            #make tube position json before setting up new plate json
        tube_json = []
        for tube in self.plate.tubes:
            if tube.barcode:
                tube.position["PTb"] = {"TbBCR": tube.barcode}
            tube_json.append(tube.position)
        #tube_json = [tube.position for tube in self.plate.tubes]
        
        # if '1.9' in self.plate.size:
        #     self.biobankid = 2
        # elif '.5' in self.plate.size:
        #     self.biobankid = 1
        # else: 
        #     self.biobankid = 3 
        #     return #if wrong ml type what to do to handle?
            
        json_data["STXRequest"]["Plates"] = {
                            "PltBCR": self.plate.barcode,   #TODO needs work as barcode solution still TBD either use this or PltUID
                            "PltTPos": tube_json,
                            "PltType": "1" if self.biobankid == 1 else "2" #1 is .5ml 2 is 1.9ml need to reverse at some point
                        }
        if self.parameters != None:
            json_data['STXRequest']['Command']['Parameters'] = self.parameters
        #picks out platetype from plates
        #throws error if plate is empty
        logger.info(json.dumps(json_data))
        return util.json_to_xml(json.dumps(json_data))

    #maps a plate's size to a specific type
    def tube_size_to_host(self, plate):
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
    biobankid: str=None
    
    def toxml(self): #convert tube positions to px pya among other things in xml file
        
        if self.biobankid == 3:
            logger.error("Incorrect plate type size specified. This should not happen")
            #TODO for incorrect platetypes, we should make a custom error response from our side to UNS
            return
        
        json_data = {"STXRequest": {
                            "Command": {
                                "ID": self.cmdid,
                                "Cmd": "RetrievePlate",
                                "User": self.userid,
                                "Transferstation": self.transferstation
                            }
                        }
                     }
        if self.parameters != None:
            json_data['STXRequest']['Command']['Parameters'] = self.parameters
        if self.barcode != None:
            json_data['STXRequest']['Plates'] = {"PltBCR": self.barcode}
        logger.info(json.dumps(json_data))
        return util.json_to_xml(json.dumps(json_data))
    

@dataclass
class PickCommand(Command):
    cmdid: str #uses timestamp to create unique iding of command sent
    userid: str
    partition: str=None #optional
    parameters: List[str]=None
    tubes: List[str] = None #for pick tubes will need to be a customized list of json
    biobankid: str=None
    
    def getallbarcodes(self):
        tubes = []
        for tube in self.tubes:
            if "RckBCR" in tube:
                tubes.append(tube["RckBCR"])
        return tubes
    
    def toxml(self): #convert tube positions to px pya among other things in xml file
        
        if self.biobankid == 3:
            logger.error("Incorrect plate type size specified. This should not happen")
            #TODO for incorrect platetypes, we should make a custom error response from our side to UNS
            return
        
        json_data = {"STXRequest": {
                            "Command": {
                                "ID": self.cmdid,
                                "Cmd": "PickTubes",
                                "User": self.userid,
                            }
                            
                        }
                     }
        if self.parameters != None:
            json_data['STXRequest']['Command']['Parameters'] = self.parameters
            
        #dealing with customized tube setup: will and can include plate barcode and will need
        #to be processed in xml
        json_data['STXRequest']["Tubes"] = []
        for tube in self.tubes:
            if "RckBCR" in tube:
                tube_json = {
                        "Tube": tube["Tube"],
                        "Plate": {
                        "PltBCR": tube["RckBCR"],
                        "PltType": '1' if '0.5' in tube["PltType"] else '2'
                        }
                    }
                #NOTE: we do not need PltTPos for pick jobs, but if it exists, will check for exact placement requests
                if "PltTPos" in tube:
                    tube_json["PltTPos"] = tube['PltTPos']
                    
                # json_data['STXRequest']["Tubes"].append({ 
                #     "Tube": tube["Tube"],
                #     "Plate": {
                #         "RckBCR": tube["RckBCR"]
                #     }})
                json_data['STXRequest']["Tubes"].append(tube_json)
                
            else:
                json_data['STXRequest']["Tubes"].append(tube)
        
        #json_data['STXRequest']["Tubes"] = self.tubes
        
        logger.info(json.dumps(json_data))
        return util.json_to_xml(json.dumps(json_data))

