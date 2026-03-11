from dataclasses import dataclass, asdict
import abc
from typing import List
import json
from loguru import logger
from icecream import ic
from unsbiobank.domain.udt import Plate, Tube, Parameter
import threading
from unsbiobank.domain import util
import os

#writing events and commands having an event class (internal) and an external event class which specifies the topic (would be a class property) to publish to
class Event:
    
    #function only used for export, pick commands because of mqtt context: import's version is handled in commands.py
    def platetype_to_cmd(self):
        if '1.9' in self.plttype:
            return 2
        elif '.5' in self.plttype:
            return 1
        else: 
            return 3 
        
    # map partition type from UI to a usable partition value for the XML command
    # gets called in handlers - acts as bridge for giving partition information to command
    def purpose_to_partition(self, plate = None):
        #1. Protein control retain
        #2. Analyte        
        #NOTE: we are only using below block as a test before we conclude the final
        #destinations for the mapping:
        #TODO: create block of code where using dev just has plates sent to a fixed partition, but
        # prod has partitions setup in certain locations
        #TODO: Does there need to be a partition/purpose for pick jobs?
        if plate == None:
            logger.info("Plate is set as None. Detecting Pick job.  TBD on how to handle it as of now.")
        if os.getenv("FLASK_ENV")=="development" or os.getenv("FLASK_ENV")=="local": #uses fixed partitions for local/dev work
            if '.5' in plate.size:
                return "Storage1"
            elif '1.9' in plate.size:
                return "Test_21"
            else: 
                logger.error("Incorrect plate size.  Please try a command request with a proper plate size.")         
        else: #handles prod deployments
            if '.5' in plate.size:
                return "Storage1"
            elif '1.9' in plate.size:
                return "Test_21"
            else: 
                logger.error("Incorrect plate size.  Please try a command request with a proper plate size.") 
        # if self.purpose == 'Protein Control Retain':
        #     logger.info("found matching purpose. changing to alternate name now:")
        #     self.purpose = "Storage1"
        return
        

# @dataclass
# class JobResponse(Event):
#     pass

#need this for case on jobs being in limbo 
@dataclass
class ExpiredJob(Event):
    pass

#takes mqtt-uns request, processes a import command
#import request takes from store plate command, so it will only take 1 plate for now
@dataclass
class ImportRequest(Event):
    transferstation: str
    purpose: str #alternative naming for partitions (TBD)
    plates: List[Plate] #if multiple plates yield different sizes make into separate jobs
    parameters: List[str]=None #representative of the Liconic interface entries/inputs in simulation
    barcode: str=None #optional as plate should contain barcode already
    userid: str=None 
    #hostname: str = None
    
    #we need to know what mqtt will consume from UNS before finalizing function
    def from_json(self, request):
        """
        Creates an event instance from JSON data.
        Accepts both JSON strings and dicts.
        """
        logger.info(f"handling message in bus at: {threading.current_thread()}")
        # Parse JSON string if needed
        if isinstance(request, str):
            request_load = json.loads(request)
        else:
            request_load = request
        #first case: if request is a WHOLE import request from mqtt (using for dev testing)
        if "STXRequest" in request_load:
            ic("request is a whole json command. processing now")
            request_load = request_load["STXRequest"]
        else:
            #second case: if UNS request is not like the intended XML import command (most likely in prod)
            ic("request is a partial json command. will need to parse through")
        cmd = request_load['Command']
        params = []
        plate_fld = ic(request_load['Plates'])
        
        for plate in plate_fld:  #covers duplicate plates
            tubes = []
            ic(plate)

            # for key in plate: #checking all keys but not needed
            #ic(key)
            if 'PltTPos' in plate: #all tube information goes here
                for tube in plate['PltTPos']:
                    tubepos = {"PX": tube["PX"], "PY":tube["PY"], "PYA":tube["PYA"], "PTV":tube["PTV"]}
                    tube_barcode = tube['TbBCR'].split(':')[1] if 'TbBCR' in tube else None
                    
                    # Extract optional metadata from root level of tube (incoming JSON format)
                    sample_name = None  # Sample Name/1D Barcode (PMN...) to be stored in INFO tag
                    molecule = None     # TbM - Molecule (REGN...)
                    
                    # Check root level first for SmpBCR/SmpBRC (sample barcode)
                    if 'SmpBCR' in tube:
                        sample_name = tube['SmpBCR']
                        logger.debug(f"Tube {tube_barcode} sample_name (SmpBCR): {sample_name}")
                    elif 'SmpBRC' in tube:
                        sample_name = tube['SmpBRC']
                        logger.debug(f"Tube {tube_barcode} sample_name (SmpBRC): {sample_name}")
                    
                    # Check for molecule at root level
                    if 'TbM' in tube:
                        molecule = tube['TbM']
                        logger.debug(f"Tube {tube_barcode} molecule (TbM): {molecule}")
                    
                    # Also check PTb if it exists (for compatibility with XML-based input)
                    if 'PTb' in tube:
                        ptb = tube['PTb']
                        if not sample_name:  # Only use PTb if not already found at root
                            sample_name = ptb.get('TbUID')
                        if not molecule:
                            molecule = ptb.get('TbM')
                    
                    tubes.append(Tube(tube_barcode, tubepos, tube['PTV'], sample_name, molecule))
                    
            self.plates.append(Plate(plate['RckBCR'], tubes, plate['PltType']))
        #self.barcode = plate_fld['RckBCR'] if 'PltUID' not in plate_fld else plate_fld['PltUID']
            
        for key in cmd:
            if 'Parameters' == key: 
                params = cmd[key]
        self.parameters = params if params != [] else None

        # self.plates.append(Plate(plate_fld['RckBCR'], tubes, plate_fld['PltType']))
        self.purpose = cmd['Partition'] if "Partition" in cmd else None
        self.transferstation = cmd['Transferstation']
        if 'User' in cmd:
            self.userid = cmd['User']
        else:
            logger.error("we need a user specified!")
            self.userid = "UnknownUser"
        # ic(self)
                    
        return self
    
    #any logic for assembling this to a command will be here: nothing needed yet
    def to_command(self):
        pass
    
    def platetype_to_cmd(self, plate):
        if '1.9' in plate.size:
            return 2
        elif '.5' in plate.size:
            return 1
        else: 
            return 3 
    
    #map partition type from UI to a usable partition value for the XML command
    # def purpose_to_partition(self, plate):
    #     #1. Protein control retain
    #     #2. Analyte        
    #     #NOTE: we are only using below block as a test before we conclude the final
    #     #destinations for the mapping:
    #     if os.getenv("FLASK_ENV")=="development" or os.getenv("FLASK_ENV")=="local": #uses fixed partitions for local/dev work
    #         if '.5' in plate.size:
    #             return "Storage1"
    #         elif '1.9' in plate.size:
    #             return "Test_21"
    #         else: 
    #             logger.error("Incorrect plate size.  Please try a command request with a proper plate size.")         
    #     else: #handles prod deployments
    #         #TODO: create block of code where using prod
    #         # has partitions setup in certain locations
    #         if '.5' in plate.size:
    #             return "Storage1"
    #         elif '1.9' in plate.size:
    #             return "Test_21"
    #         else: 
    #             logger.error("Incorrect plate size.  Please try a command request with a proper plate size.") 
    #     return
        # return self.purpose #use this for the main partition 

@dataclass
class ExportRequest(Event):
    transferstation: str
    #purpose: str #alternative naming for partitions - NOTE: might not be needed for this job since parameters id's purpose
    #plates: Plate #one plate being exported at a time
    parameters: List[str]=None #includes the partition/purpose and whether is a pickjob export
    barcode: str=None #main way to identify plate (either stores barcode or userid)
    pltuid: str=None #secondary identification for plate references in export (dont recommend to use)
    plttype: str=None
    userid: str=None 
    #hostname: str=None
    
    def from_json(self, request):
        # Parse JSON string if needed
        if isinstance(request, str):
            request_load = json.loads(request)
        else:
            request_load = request
        #first case: if request is a WHOLE import request from mqtt (using for dev testing)
        #will test this option before moving to second case
        if "STXRequest" in request_load:
            ic("request is a whole json command. processing now")
            request_load = request_load["STXRequest"]
        else:
            #second case: if UNS request is not like the intended XML import command (most likely in prod)
            ic("request is a partial json command. will need to parse through")
        cmd = request_load['Command']
        params = []
        try: #since plate field is optional...
            plate_fld = ic(request_load['Plates'])
            if 'PltUID' not in plate_fld:
                self.barcode = plate_fld['RckBCR'] 
            else:
                self.pltuid = plate_fld['PltUID']
                
            ic("here")
        except:
            logger.info("Either barcode for plate was not provided or plate in request does NOT exist.")
        
        #check for parameters
        for key in cmd:
            if 'Parameters' == key: #covers duplicate parameters in json
                #params.append( Parameter(cmd[key]['Parameter'], cmd[key]['Value'] if 'Value' in cmd[key] else None) )
                params = cmd[key]
        self.parameters = params if params != [] else None
        self.plttype = cmd['PltType']
        #self.purpose = cmd['Partition']
        self.transferstation = cmd['Transferstation']
        if 'User' in cmd:
            self.userid = cmd['User']
        else:
            logger.error("we need a user specified!")
            self.userid = "UnknownUser"
        
        return self
    
    # def platetype_to_cmd(self):
    #     if '1.9' in self.plttype:
    #         return 2
    #     elif '.5' in self.plttype:
    #         return 1
    #     else: 
    #         return 3 
    
    #NOTE: for now we keep this but do we need it now that parameters covers the need of this function?
    def purpose_to_partition(self):
        if '.5' in plate.size:
            return "Storage1"
        elif '1.9' in plate.size:
            return "Test_21"
        else: 
            logger.error("Incorrect plate size.  Please try a command request with a proper plate size.") 
        
        # return "Storage11" 

    

@dataclass
class PickRequest(Event):
    """
    Single-plate pick request event from MQTT.
    
    Represents a request to pick specified tubes from a source partition and place them
    on a destination plate. Parses JSON from UNS via `from_json()` method.
    
    Attributes:
        tubes: List of tube barcodes to pick
        parameters: Optional list of additional parameters (e.g., source partition)
        purpose: Purpose/partition identifier for tube retrieval
        plttype: Plate type ("0.5" or "1.9") indicating 0.5ml or 1.9ml tubes
        userid: User ID requesting the pick
        source_partition: Optional user-specified source partition (uses default if None)
    """
    tubes: List[str]=None
    parameters: List[str]=None #representative of the Liconic interface entries/inputs in simulation
    purpose: str=None #alternative naming for partitions (TBD)
    plttype: str=None
    userid: str=None
    source_partition: str=None  # Optional user-specified source partition (uses default if None)
    #hostname: str=None

#TODO: Add MultiPickRequest dataclass below PickRequest. Accepts {"1.9": [...], "0.5": [...], "target": "...", "User": "..."}? Confirm data format with team before implementation. Include from_json() method and itterate throught the plates (iterate_plates()) to yield platetype and barcode.
    
    def from_json(self, request):
        # Parse JSON string if needed
        if isinstance(request, str):
            request_load = json.loads(request)
        else:
            request_load = request
        #first case: if request is a WHOLE import request from mqtt (using for dev testing)
        #will test this option before moving to second case
        if "STXRequest" in request_load:
            ic("request is a whole json command. processing now")
            request_load = request_load["STXRequest"]
        else:
            #second case: if UNS request is not like the intended XML import command (most likely in prod)
            ic("request is a partial json command. will need to parse through")
        cmd = request_load['Command']
        params = []
        
        #check for parameters
        for key in cmd:
            if 'Parameters' == key: #covers duplicate parameters in json
                #params.append( Parameter(cmd[key]['Parameter'], cmd[key]['Value'] if 'Value' in cmd[key] else None) )
                params = cmd[key]
        self.parameters = params if params != [] else None
        
        # Extract source_partition from parameters if provided by user
        # This allows users to override the default source partition
        if self.parameters:
            for param in self.parameters:
                if param.get("Parameter") == "Source Partition":
                    self.source_partition = param.get("Value")
                    logger.info(f"User specified Source Partition: {self.source_partition}")
                    break
        
        try: 
            self.tubes = ic(request_load['Tubes']) #we will just keep anything inside tubes as is as rest of items are provided here:
        except:
            logger.info("No information provided on list of tubes. Request will not be continued..")
            #need to make sure that command does not process to a xml command if this occurs
        if "Partition" in cmd:
            self.purpose = cmd["Partition"]
        
        self.plttype = "1" if cmd['PltType'] == "0.5" else "2"
        if 'User' in cmd:
            self.userid = cmd['User']
        else:
            logger.error("we need a user specified!")
            self.userid = "UnknownUser"
        
        # logger.info(self)
        return self

    # def platetype_to_cmd(self):
    #     if '1.9' in self.plttype: 
    #         return 2
    #     elif '.5' in self.plttype:
    #         return 1
    #     else: 
    #         return 3 
    
    # def purpose_to_partition(self):
    #     #eventually map purpose (user definited definition of partition) to Liconic partition type
    #     #return self.purpose
    #     if '.5' in plate.size:
    #         return "Storage1"
    #     elif '1.9' in plate.size:
    #         return "Test_21"
    #     else: 
    #         logger.error("Incorrect plate size.  Please try a command request with a proper plate size.") 
        
@dataclass
class MultiPickRequest(Event):
    """
    Multi-plate pick request. Groups tubes by plate type and picks from multiple sources.
    
    Input JSON format:
    {
        "1.9": ["MX1000", "MX10001"],
        "0.5": ["MX2000"],
        "target": "Interface1",
        "User": "username", # defaults to PMPDBiobank_user if not provided
        "source_partition": "Storage1"  # Optional - uses default based on plate type if not provided
    }
    
    tube_groups: dict of plate_type -> list of tube barcodes
    target: str destination interface
    userid: str user making the request
    source_partition: str optional user-specified source partition (uses default if None)
    """
    tube_groups: dict = None  # {"1.9": [...], "0.5": [...]}
    target: str = None 
    userid: str = None
    source_partition: str = None  # Optional user-specified source partition
    
    def from_json(self, request):
        """Parse JSON into MultiPickRequest. Accepts string or dict."""
        ic('Parsing MultiPickRequest')
        
        # Handle string input
        if isinstance(request, str):
            request_load = json.loads(request)
        else:
            request_load = request
        
        # Handle nested STXRequest (if wrapped)
        if "STXRequest" in request_load:
            request_load = request_load["STXRequest"]
        
        # Pop "Cmd" field if present (used only for routing in on_command, not needed here)
        request_load.pop("Cmd", None)
        
        # Extract target
        target = request_load.pop("target", None)
        if target is None:
            logger.error("MultiPickRequest missing 'target' field")
            raise ValueError("Missing required field: target")
         
        # Extract user (optional)
        userid = request_load.pop("User", "PMPDBiobank_user")
        
        # Extract source_partition if provided (optional - uses default if not specified)
        source_partition = request_load.pop("source_partition", None)
        if source_partition:
            logger.info(f"User specified Source Partition: {source_partition}")
        
        # Remaining fields are plate types with tube barcode lists
        tube_groups = {}
        for plate_type, tubes in request_load.items():
            if isinstance(tubes, list) and len(tubes) > 0:
                tube_groups[plate_type] = tubes
        
        # Validate we have data
        if not tube_groups:
            logger.error("MultiPickRequest has no valid tube groups")
            raise ValueError("No valid tube groups provided")
        
        ic(tube_groups, target, userid, source_partition)
        
        # Set instance fields and return self (following existing pattern)
        self.tube_groups = tube_groups
        self.target = target
        self.userid = userid
        self.source_partition = source_partition
        
        return self
    
    def platetype_to_cmd(self, plate_type: str) -> int:
        """Map plate type string to biobank command ID."""
        if '1.9' in plate_type:
            return 2
        elif '.5' in plate_type:
            return 1
        else:
            return 3
        

@dataclass
class ImportResponse(Event):
    """
    Response event from Liconic biobank after import plate command.
    
    Parsed from XML response returned by Liconic REST API. Contains status information
    and error details if present. Converts response to JSON for MQTT publication.
    
    Attributes:
        cmdid: Command identifier (defaults to "Single Import")
        transferstation: Transfer station where import occurred
        purpose: Purpose/partition type (optional)
        errormsg: Error message if import failed, "None" if successful
        barcode: Plate barcode that was imported
        hostname: Liconic server ID (biobank host identifier)
        userid: User who requested the import
        jobid: Job ID assigned by Liconic for tracking
    """
    cmdid: str="Single Import"
    transferstation: str=None
    purpose: str=None #partition type: do we need in response?
    errormsg: str=None
    barcode: str=None 
    hostname: str = None
    userid: str = None
    jobid: str = None

    #assign xml response from liconic to dataclass content
    def fromxml(self, xml_data, transferstation):
        # ic(xml_data)
        json_data = json.loads(util.xml_to_json(xml_data))
        # ic(json_data)
        #self.cmdid = json_data["STXRequest"]["Command"]["Cmd"]
        try:
            self.errormsg = "None" if json_data["STXRequest"]["Answer"]["Status"] == "OK" else json_data["STXRequest"]["Answer"]["ErrMsg"]
        except Exception as e: #covers when connection to API is broken or if server is turned off:
            logger.warning(e)
            self.errormsg = json_data["Error"]
        # ic(self.errormsg)
        self.transferstation = transferstation
        self.jobid = json_data["STXRequest"]["Command"]["ID"]
        
        return self
    
    def tojson(self):
        #convert python dataclass fields to response json going to MQTT publisher on handlers
        
        json_data = {
                    "Response": json.dumps({
                        "Cmd": self.cmdid,
                        "User": self.userid if not self.userid == None else "jason.cariaga",
                        "Transferstation": self.transferstation,
                        "Error": self.errormsg,
                        "JobID": self.jobid                       
                    })
                     }
        # logger.info(json_data)
        return json.dumps(json_data)

    
@dataclass
class ExportResponse(Event):
    """
    Response event from Liconic biobank after export plate command.
    
    Parsed from XML response returned by Liconic REST API. Contains status and error
    information for the retrieve/export operation. Converts response to JSON for MQTT.
    
    Attributes:
        cmdid: Command identifier (defaults to "Single Export")
        transferstation: Transfer station where export occurred  
        purpose: Purpose/partition type (optional)
        errormsg: Error message if export failed, "None" if successful
        barcode: Plate barcode that was exported
        hostname: Liconic server ID (biobank host identifier)
        userid: User who requested the export
        jobid: Job ID assigned by Liconic for tracking
    """
    cmdid: str="Single Export"
    transferstation: str=None
    purpose: str=None #partition type: do we need in response?
    errormsg: str=None
    barcode: str=None 
    hostname: str = None
    userid: str = None
    jobid: str = None
    
    #assign xml response from liconic to dataclass content
    def fromxml(self, xml_data, transferstation):
        json_data = json.loads(util.xml_to_json(xml_data))
        ic(json_data)
        #self.cmdid = json_data["STXRequest"]["Command"]["Cmd"]
        try:
            self.errormsg = "None" if json_data["STXRequest"]["Answer"]["Status"] == "OK" else json_data["STXRequest"]["Answer"]["ErrMsg"]
        except Exception as e: #covers when connection to API is broken or if server is turned off:
            logger.warning(e)
            self.errormsg = json_data["Error"]
        ic(self.errormsg)
        self.transferstation = transferstation
        self.jobid = json_data["STXRequest"]["Command"]["ID"]
        return self
    
    def tojson(self):
        #convert python dataclass fields to response json going to MQTT publisher on handlers
        
        json_data = {
                    "Response": str({
                        "Cmd": self.cmdid,
                        "User": self.userid if not self.userid == None else "jason.cariaga",
                        "Transferstation": self.transferstation,
                        "Error": self.errormsg,
                        "JobID": self.jobid                           
                    })
                     }
        return json.dumps(json_data)
    
@dataclass
class PickResponse(Event):
    """
    Response event from Liconic biobank after pick tube command.
    
    Parsed from XML response returned by Liconic REST API 'PickTubes' command.
    Contains status information and error details if the pick operation failed.
    Converts response to JSON for MQTT publication back to UNS.
    
    Attributes:
        cmdid: Command identifier (defaults to "Pick Job")
        purpose: Purpose/partition type (optional)
        errormsg: Error message if pick failed, "None" if successful
        hostname: Liconic server ID (biobank host identifier)
        userid: User who requested the pick
        jobid: Job ID assigned by Liconic for tracking
    """
    cmdid: str="Pick Job"
    purpose: str=None #partition type: do we need in response?
    errormsg: str=None
    hostname: str = None
    userid: str = None
    jobid: str = None
    
    #assign xml response from liconic to dataclass content
    def fromxml(self, xml_data):
        json_data = json.loads(util.xml_to_json(xml_data))
        ic(json_data)
        #self.cmdid = json_data["STXRequest"]["Command"]["Cmd"]
        try:
            self.errormsg = "None" if json_data["STXRequest"]["Answer"]["Status"] == "OK" else json_data["STXRequest"]["Answer"]["ErrMsg"]
        except Exception as e: #covers when connection to API is broken or if server is turned off:
            logger.warning(e)
            self.errormsg = json_data["Error"]
        ic(self.errormsg)
        self.jobid = json_data["STXRequest"]["Command"]["ID"]
        return self

    def tojson(self):
        json_data = {
                    "Response": str({
                        "Cmd": self.cmdid,
                        "User": self.userid if not self.userid == None else "jason.cariaga",
                        "Error": self.errormsg,
                        "JobID": self.jobid                           
                    })
                     }
        return json.dumps(json_data)

#created when determining that queue is ready to send next event to commands
#take info from websocket and handle
#store whole message from start_ws into here and then run handler
@dataclass
class BiobankStatusChange(Event):
    device: str
    init: bool
    busy: bool
    ready: bool
    disabled: bool
    error: int=None
    door: str=None
    hostname: int = None
    
    def tojson(self):
        json_data = {
            "Response": str({
                        "Device": self.device,
                        "init": self.init,
                        "busy": self.busy,
                        "ready": self.ready,
                        "disabled": self.disabled,
                        "error": "None" if self.error == None else self.error,
                        "door": "None" if self.door == None else self.door                       
                    })   
        }
        logger.info(json_data)
        return json.dumps(json_data)

@dataclass
class ErrJobResponse(Event):
    jobid: str
    errormsg: str
    hostname: str = None
    cmdtype: str = None
    
    def tojson(self):
        json_data = {
            "Response": str({
                        "CmdID": self.jobid,
                        "errormsg": self.errormsg,
                        "hostname": self.hostname,
                        "JobType": self.cmdtype
                        })   
        }
        logger.info(json_data)
        return json.dumps(json_data)
    
@dataclass 
class BiobankJobStatus(Event):
    hostname: int
    jobid: str = None
    jobstatus: str = None #["Running", "Done", "Failed/Stopped", "Created"]
    jobtype: str = None #["Export", "Import", "PickTube"]
    eventlistenermsg: str = None     

    def from_xml(self, msg):
        newjson = util.xml_to_json(msg)
        # logger.info(newjson)
        return newjson
    
    def tomsg(self, msg):
        json_data = {
            "Response": str({
                        "jobid": self.jobid,   
                        "hostname": self.hostname                  
                    })   
        }
        # logger.info(json_data)
        return json.dumps(json_data)
    
    
#what API posts to us, or what we receive on MQTT json side before transforming to an xml command 