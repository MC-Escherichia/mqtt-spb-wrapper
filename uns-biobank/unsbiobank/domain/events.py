from dataclasses import dataclass, asdict
import abc
from typing import List
import json
from loguru import logger
from icecream import ic
from unsbiobank.domain.udt import Plate, Tube
import threading

#writing events and commands having an event class (internal) and an external event class which specifies the topic (would be a class property) to publish to
class Event:
    pass

@dataclass
class JobResponse(Event):
    pass

#need this for case on jobs being in limbo 
@dataclass
class ExpiredJob(Event):
    pass

#TODO: integrate command and handlers to perform import job command and results
#takes mqtt-uns request, processes a import command
#import request takes from store plate command, so it will only take 1 plate for now
@dataclass
class ImportRequest(Event):
    transferstation: str
    purpose: str #alternative naming for partitions (TBD)
    plates: List[Plate]
    
    #we need to know what mqtt will consume from UNS before finalizing function
    def from_json(self, request):
        logger.info(f"handling message in bus at: {threading.current_thread()}")
        request_load = ic(json.loads(request))
        #first case: if request is a WHOLE import request from mqtt (using for dev testing)
        #will test this option before moving to second case
        if "STXRequest" in request_load:
            ic("request is a whole json command. processing now")
            request_load = request_load["STXRequest"]
        else:
            #second case: if UNS request is not like the intended XML import command (most likely in prod)
            ic("request is a partial json command. will need to parse through")
        cmd = request_load['Command']
        tubes = []
        plate_fld = ic(request_load['Plates'])
        for key in plate_fld: #covers duplicate fields for listing tube pos's
            ic(key)
            if 'PltTPos' == key: #all tube information goes here
                try:
                    if 'PTb' in plate_fld['PltTpos']: #PTb is tube metadata
                        tubes.append( Tube(plate_fld[key]['PTb']['TbBCR'], plate_fld[key], plate_fld[key]['PTV']) )
                except:
                    logger.info("No PTb found. using rest of plate data for tube context:")
                    tubes.append( Tube('', plate_fld[key], plate_fld[key]['PTV']) )
                    

        self.plates.append(Plate(plate_fld['PltBCR'], tubes, plate_fld['PltType']))
        self.purpose = cmd['Partition']
        self.transferstation = cmd['Transferstation']
        ic(self)

        #do something with assigning fields using the request?
            
        return self
    
    #transfers data to import command?
    def to_command(self):
        
        pass
    
    def purpose_to_partition(self):
        #eventually map purpose (user definited definition of partition) to Liconic partition type
        return self.purpose

@dataclass
class ExportRequest(Event):
    pass

@dataclass
class PickRequest(Event):
    pass


@dataclass
class ImportResponse(Event):
    id: str
    transferstation: str
    
    def fromxml(self):
        pass
    
    def tojson(self):
        pass

    
#what API posts to us 