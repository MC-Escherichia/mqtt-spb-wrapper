import sys
import abc
import os
from loguru import logger
from icecream import ic
import json
import xml.etree.ElementTree as ET
from unsbiobank.domain import util
import requests
from unsbiobank.domain import commands, events
from unsbiobank.service_layer import config, unit_of_work
import xml.dom.minidom
from websockets.sync.client import connect
import pykka
import time
import asyncio
import websocket
import rel
from icecream import ic
import threading
import traceback
import requests
import re

#TODO: two biobankapi's to represent the two hostnames based on tube/plate size (1.9 , .5 ) 
class Abstract_Biobank():
    url:str
    def send_liconic_cmd(self, xmlcommand, cmdname: str):
        """
        Send an XML command to the Liconic API endpoint via HTTP POST.
        
        Constructs the full endpoint URL by appending the command name to the base URL,
        sends the XML payload with appropriate headers, and returns the raw response content.
        Logs warnings if connection fails and provides user-friendly error messages.
        
        Args:
            xmlcommand: XML string representing the command to send
            cmdname: Name of the endpoint (e.g., 'import', 'export', 'pick')
        
        Returns:
            Response content (bytes) from the API, or error message string if connection fails
        """
        try:
            response = requests.post(self.url + cmdname, data=xmlcommand, \
            headers={'Content-type': 'application/xml; charset=UTF-8'})
        except Exception as e:
            logger.warning(e)
            return "Connection to the Liconic API is broken.  Please check if Liconic system is running Apache server."
        return response.content
            
        
    def importing(self, cmd: commands.ImportCommand):        
        """
        Convert an import command to XML and send it to the Liconic import endpoint.
        
        Takes an ImportCommand object, converts it to XML format, logs the formatted
        XML for debugging, and sends it to the Liconic API's import endpoint.
        
        Args:
            cmd: ImportCommand object containing plate and import parameters
        
        Returns:
            Response content from the Liconic API
        """
        #use util definition to convert python command to xml
       
        logger.info("sending import command")
        xmlcommand = cmd.toxml()
        dom = xml.dom.minidom.parseString(xmlcommand) # or xml.dom.minidom.parseString(xml_string)
        pretty_xml_as_string = dom.toprettyxml()
        logger.info(pretty_xml_as_string)
        response = self.send_liconic_cmd(xmlcommand, 'import')
        return response
          
    def exporting(self, cmd: commands.ExportCommand):
        """
        Convert an export (retrieve plate) command to XML and send it to the Liconic export endpoint.
        
        Takes an ExportCommand object, converts it to XML format, logs the formatted
        XML for debugging, and sends it to the Liconic API's export endpoint.
        
        Args:
            cmd: ExportCommand object containing plate barcode and export parameters
        
        Returns:
            Response content from the Liconic API
        """
        #self.url = 'http://TTLSWNPR149153:8080/Scheduler/webresources/xml/export' 
        logger.info("sending export command")
        xmlcommand = cmd.toxml()
        dom = xml.dom.minidom.parseString(xmlcommand) # or xml.dom.minidom.parseString(xml_string)
        pretty_xml_as_string = dom.toprettyxml()
        logger.info(pretty_xml_as_string)
        response = self.send_liconic_cmd(xmlcommand, 'export')
        return response
    
    def picking(self, cmd: commands.PickCommand):
        """
        Convert a pick (tube picking) command to XML and send it to the Liconic pick endpoint.
        
        Takes a PickCommand object, converts it to XML format, logs the formatted
        XML for debugging, and sends it to the Liconic API's pick endpoint.
        
        Args:
            cmd: PickCommand object containing tube and destination partition information
        
        Returns:
            Response content from the Liconic API
        """
        #self.url = 'http://TTLSWNPR149153:8080/Scheduler/webresources/xml/pick' 
        logger.info("sending pick command")
        xmlcommand = cmd.toxml()
        dom = xml.dom.minidom.parseString(xmlcommand) # or xml.dom.minidom.parseString(xml_string)
        pretty_xml_as_string = dom.toprettyxml()
        logger.info(pretty_xml_as_string)
        response = self.send_liconic_cmd(xmlcommand, 'pick')
        return response




#receives UNS json commmand requests and converts to xml and POSTS to liconic api
#covers tube size of 0.5ml
class LiconicBioBankAPI():
    url: str
    def __init__(self):
        """
        Initializes the API client for the first Liconic biobank, setting up the base URL from configuration.
        """
        self.conf = config.configfile["dev"]["liconicapi1"] #TODO: change depending on where application is placed
        self.url = f'http://{self.conf["hostname"]}:{self.conf["port"]}/Scheduler/webresources/xml/'
        logger.info(f"url set as {self.url}")
        pass
    
    def get_jobstatuses(self):
        """
        Fetch the current job status list from the Liconic scheduler.
        
        Performs a GET request to the Liconic scheduler endpoint to retrieve all current
        job statuses. Decodes the response from bytes to UTF-8 string for processing.
        
        Returns:
            Job status XML/JSON string from the API, or error message if request fails
        """
        try:
            response = requests.get(f'http://{self.conf["hostname"]}:{self.conf["port"]}/Scheduler/webresources/scheduler/jobs')
        except Exception as e:
            logger.error(e)
            return f"Error reached: {e}"
        return response.content.decode('utf-8')
        
    def send_liconic_cmd(self, xmlcommand, cmdname: str):
        """
        Sends an XML command to the Liconic API using HTTP POST. 
        Handles connection errors and returns the response.
        """
        try:
            response = requests.post(self.url + cmdname, data=xmlcommand, \
            headers={'Content-type': 'application/xml; charset=UTF-8'})
        except Exception as e:
            logger.warning(e)
            return "Connection to the Liconic API is broken.  Please check if Liconic system is running Apache server."
        return response.content
            
        
    def importing(self, cmd: commands.ImportCommand):
        """
        Convert an import command to XML and send it to the Liconic import endpoint.
        
        Takes an ImportCommand object, converts it to XML format, logs the formatted
        XML for debugging, and sends it to the Liconic API's import endpoint for processing.
        
        Args:
            cmd: ImportCommand object containing plate and import parameters
        
        Returns:
            Response content from the Liconic API
        """
        #use util definition to convert python command to xml
        #self.url = 'http://TTLSWNPR149153:8080/Scheduler/webresources/xml/import' 
        
        logger.info("sending import command")
        xmlcommand = cmd.toxml()
        dom = xml.dom.minidom.parseString(xmlcommand) # or xml.dom.minidom.parseString(xml_string)
        pretty_xml_as_string = dom.toprettyxml()
        logger.info(pretty_xml_as_string)
        response = self.send_liconic_cmd(xmlcommand, 'import')
        return response
          
    def exporting(self, cmd: commands.ExportCommand):
        """
        Convert an export (retrieve plate) command to XML and send it to the Liconic export endpoint.
        
        Takes an ExportCommand object, converts it to XML format, logs the formatted
        XML for debugging, and sends it to the Liconic API's export endpoint for processing.
        
        Args:
            cmd: ExportCommand object containing plate barcode and export parameters
        
        Returns:
            Response content from the Liconic API
        """
        #self.url = 'http://TTLSWNPR149153:8080/Scheduler/webresources/xml/export' 
        logger.info("sending export command")
        xmlcommand = cmd.toxml()
        dom = xml.dom.minidom.parseString(xmlcommand) # or xml.dom.minidom.parseString(xml_string)
        pretty_xml_as_string = dom.toprettyxml()
        logger.info(pretty_xml_as_string)
        response = self.send_liconic_cmd(xmlcommand, 'export')
        return response
    
    def picking(self, cmd: commands.PickCommand):
        """
        Convert a pick (tube picking) command to XML and send it to the first Liconic pick endpoint.
        
        Takes a PickCommand object, converts it to XML format, logs the formatted
        XML for debugging, and sends it to the Liconic API's pick endpoint.
        
        Args:
            cmd: PickCommand object containing tube and destination partition information
        
        Returns:
            Response content from the Liconic API
        """
        #self.url = 'http://TTLSWNPR149153:8080/Scheduler/webresources/xml/pick' 
        logger.info("sending pick command")
        xmlcommand = cmd.toxml()
        dom = xml.dom.minidom.parseString(xmlcommand) # or xml.dom.minidom.parseString(xml_string)
        pretty_xml_as_string = dom.toprettyxml()
        logger.info(pretty_xml_as_string)
        response = self.send_liconic_cmd(xmlcommand, 'pick')
        return response

#covers second tube size of 1.9ml
class LiconicBiobankAPI_2():
    """
    API client for the second Liconic biobank instance handling 1.9ml tubes.
    
    Provides the same functionality as LiconicBioBankAPI but for the second biobank
    system dedicated to larger tube sizes (1.9ml). Communicates with a separate
    Liconic server instance for import, export, and pick operations.
    """
    url: str
    def __init__(self):
        """
        Initializes the API client for the second Liconic biobank, setting up the base URL from configuration.
        
        Loads configuration for the second biobank instance from the config file and constructs
        the base URL for all API endpoints.
        """
        self.conf = config.configfile["dev"]["liconicapi2"] #TODO: change depending on where application is placed
        self.url = f'http://{self.conf["hostname"]}:{self.conf["port"]}/Scheduler/webresources/xml/'
        logger.info(f"url set as {self.url}")
        pass
    
    def get_jobstatuses(self):
        """
        Fetch the current job status list from the second Liconic scheduler.
        
        Performs a GET request to the second Liconic scheduler endpoint to retrieve all current
        job statuses. Decodes the response from bytes to UTF-8 string for processing.
        
        Returns:
            Job status XML/JSON string from the API, or error message if request fails
        """
        try:
            response = requests.get(f'http://{self.conf["hostname"]}:{self.conf["port"]}/Scheduler/webresources/scheduler/jobs')
        except Exception as e:
            logger.error(e)
            return f"Error reached: {e}"
        # response = requests.get('http://TTLSWNPR149153:8080/RegeneronReport/webresources/Report')
        #logger.info(util.xml_to_json(response.content.decode('utf-8')))
        return response.content.decode('utf-8')
        
    def send_liconic_cmd(self, xmlcommand, cmdname: str):
        """
        Send an XML command to the second Liconic API endpoint via HTTP POST.
        
        Constructs the full endpoint URL by appending the command name to the base URL,
        sends the XML payload with appropriate headers, and returns the raw response content.
        Logs warnings if connection fails and provides user-friendly error messages.
        
        Args:
            xmlcommand: XML string representing the command to send
            cmdname: Name of the endpoint (e.g., 'import', 'export', 'pick')
        
        Returns:
            Response content (bytes) from the API, or error message string if connection fails
        """
        try:
            response = requests.post(self.url + cmdname, data=xmlcommand, \
            headers={'Content-type': 'application/xml; charset=UTF-8'})
        except Exception as e:
            logger.warning(e)
            return "Connection to the Liconic API is broken.  Please check if Liconic system is running Apache server."
        return response.content
            
        
    def importing(self, cmd: commands.ImportCommand):
        """
        Convert an import command to XML and send it to the second Liconic import endpoint.
        
        Takes an ImportCommand object, converts it to XML format, logs the formatted
        XML for debugging, and sends it to the second Liconic API's import endpoint for processing.
        
        Args:
            cmd: ImportCommand object containing plate and import parameters
        
        Returns:
            Response content from the Liconic API
        """
        #use util definition to convert python command to xml
       
        logger.info("sending import command")
        xmlcommand = cmd.toxml()
        dom = xml.dom.minidom.parseString(xmlcommand) # or xml.dom.minidom.parseString(xml_string)
        pretty_xml_as_string = dom.toprettyxml()
        logger.info(pretty_xml_as_string)
        response = self.send_liconic_cmd(xmlcommand, 'import')
        return response
          
    def exporting(self, cmd: commands.ExportCommand):
        """
        Convert an export (retrieve plate) command to XML and send it to the second Liconic export endpoint.
        
        Takes an ExportCommand object, converts it to XML format, logs the formatted
        XML for debugging, and sends it to the second Liconic API's export endpoint for processing.
        
        Args:
            cmd: ExportCommand object containing plate barcode and export parameters
        
        Returns:
            Response content from the Liconic API
        """
        #self.url = 'http://TTLSWNPR149153:8080/Scheduler/webresources/xml/export' 
        logger.info("sending export command")
        xmlcommand = cmd.toxml()
        dom = xml.dom.minidom.parseString(xmlcommand) # or xml.dom.minidom.parseString(xml_string)
        pretty_xml_as_string = dom.toprettyxml()
        logger.info(pretty_xml_as_string)
        response = self.send_liconic_cmd(xmlcommand, 'export')
        return response
    
    def picking(self, cmd: commands.PickCommand):        
        """
        Convert a pick (tube picking) command to XML and send it to the second Liconic pick endpoint.
        
        Takes a PickCommand object, converts it to XML format, logs the formatted
        XML for debugging, and sends it to the second Liconic API's pick endpoint for processing.
        
        Args:
            cmd: PickCommand object containing tube and destination partition information
        
        Returns:
            Response content from the Liconic API
        """        
        #self.url = 'http://TTLSWNPR149153:8080/Scheduler/webresources/xml/pick' 
        logger.info("sending pick command")
        xmlcommand = cmd.toxml()
        dom = xml.dom.minidom.parseString(xmlcommand) # or xml.dom.minidom.parseString(xml_string)
        pretty_xml_as_string = dom.toprettyxml()
        logger.info(pretty_xml_as_string)
        response = self.send_liconic_cmd(xmlcommand, 'pick')
        return response
    
class BiobankWebSocket_1(pykka.ThreadingActor):
    url: str
    def __init__(self, uow, bus): #need uow to take biobankqueue and process new bus enqueues: 
        """
        Initializes the websocket client for the first Liconic biobank, 
        setting up the URL and references to the unit of work and message bus.
        """
        super().__init__()
        websocket.enableTrace(True)
        conf = config.configfile["dev"]["liconicapi1"]
        self.url = f'ws://{conf["hostname"]}:{conf["port"]}/stcdriver/eventsws'
        self.imp_status = None
        self.exp_status = None
        self.pick_status = None
        self.status = 1 #helps soft-force cmds to run one at a time 
        self.uow = uow
        self.bus = bus
        self.hrtbeat = 0
    
    #archiving function as mqtt_spb_wrapper stores any unchanged data 
    # def update_missing_data(self, message, prevmsg):
    #     #adding any missing info from device's previous message
    #     for key,value in prevmsg.items():
    #         if key not in message:
    #             message[key] = value
    #         elif isinstance(value, dict) and isinstance(message[key], dict):
    #             self.update_missing_data(value, message[key])
    #     return message
    
    #upon connection, liconic sends bunch of messages: 1 status from every device
    #liconic api will stop sending messages UNTIl app sends out a new command
    #basically sends messages when needing to react to new cmds
    #have start_ws able to deal with current statuses and progress queue
    #take statuses of all objects and return a spb message to publish back to uns
    #creates the events/commands for handlers to respond on
    def start_ws(self):
        """
        Connects to the websocket, listens for messages, 
        processes device status updates, and sends heartbeat/status events 
        to the message bus. Handles reconnection on errors.
        """
        logger.info("starting web socket")
        logger.info(f"ws for server1 starting at: {threading.current_thread()}")
        while True:
            try:                    
                with connect(self.url) as websocket:
                    while True:                        
                        #running web socket recv with timeout: no msg received in timeout === exception
                        try:        
                            #we will send a mqtt message right before receiving a new message or timeout
                            self.hrtbeat = self.hrtbeat + 1 if self.hrtbeat < 1000000 else 1
                            self.uow.spblistener.publish_heartbeat_dev(self.hrtbeat, 1)            
                            message = json.loads(websocket.recv(timeout = 2)) #read msg every 2 seconds
                            logger.info(message)
                        except Exception as e: #if no messages received, check for new jobs to run or look at web resources
                            nextjob = self.uow.biobankqueue.check_job()
                            if nextjob is not None:
                                if isinstance(nextjob, commands.ImportCommand):
                                    message = self.imp_status
                                elif isinstance(nextjob, commands.ExportCommand):
                                    message = self.exp_status
                                elif isinstance(nextjob, commands.PickCommand):
                                    message = self.pick_status
                                else:
                                    logger.warning("Invalid command added to queue. should not happen")
                                    continue
                            else:
                                #handling web resources for job statuses
                                self.bus.tell(events.BiobankJobStatus(hostname = 1))
                                continue
                            pass
                        
                        # #TESTING NEW CODE FOR BUGS
                        # if self.heartbeat % 4 == 0:
                        #     message = {'Level': True }
                        id = None
                        if message != None:
                            if "Device" in message:
                                id = message["Device"]["id"]
                                if 'error' in message["Device"] and message["Device"]["error"] != 0:
                                    #TODO: what to do when getting a liconic error from ws
                                    logger.warning("ERROR FOUND IN LICONIC WHILE RUNNING SIMULATED CMD. MUST BE HANDLED BY USER")
                            #NOTE: what to do with known non-device ws data? ("Shovel", "Level", "Xfer")
                            elif any(key in message for key in ["Shovel", "Level", "Xfer"]): # re.search(r"\b(Shovel|Level|Xfer)\b", message, re.IGNORECASE):# 
                                logger.warning(f"RECEIVED a known non-device websocket message: {message}")
                                continue
                            else:
                                logger.warning(f"RECEIVED an unrecognized websocket message: {message}")
                                continue  # Skip processing - no Device key present
                                                            
                        #hostname must remain as 1 for distinction btw other biobank                 
                        status = events.BiobankStatusChange(device = id, init = message["Device"]["init"] if 'init' in message["Device"] else None \
                                , busy = message["Device"]["busy"] if 'busy' in message["Device"] else None \
                                    , ready = message["Device"]["ready"] if 'ready' in message["Device"] else None \
                                        , disabled = message["Device"]["disabled"] if 'disabled' in message["Device"] else None \
                                    , error = message["Device"]["error"] if 'error' in message["Device"] else None \
                                        , door = message["Device"]["door"] if 'door' in message["Device"] else None, hostname = 1 ) #hostname = 1 for first server, 2 for 2nd web socket
                        
                        #syncing up old message data with newly updated information from ws
                        if id == "Interface11":
                            # message = self.update_missing_data(message, self.imp_status)
                            # logger.info(message)
                            self.imp_status = message
                        elif id == "Storage11":
                            # message = self.update_missing_data(message, self.exp_status)
                            # logger.info(message)
                            self.exp_status = message
                        elif id == "TubePicker11":
                            # message = self.update_missing_data(message, self.pick_status)
                            # logger.info(message)
                            self.pick_status = message
                        
                        self.bus.tell(status)
                        #handling web resources for job statuses
                        self.bus.tell(events.BiobankJobStatus(hostname = 1))
                            
                        print(f"RECEIVED: {message}")
                        
                    #this exception should only raise when inner while loop breaks due to error received
                    # from command being sent
            except ConnectionError as e: #happens if tomcat server is not on
                logger.warning("System TTSLWNPR149153: " + e)
                time.sleep(3)
                continue
            except Exception as e:
                logger.warning(e)
                traceback.print_exc()
                break
        time.sleep(1)
        ic("starting start_ws again as error occured..")
        self.start_ws()
                
                
    
                
                
#TODO: reserve web socket for second Liconic server
class BiobankWebSocket_2(pykka.ThreadingActor):
    """
    WebSocket client for the second Liconic biobank instance handling 1.9ml tubes.
    
    Extends PyKKA ThreadingActor to asynchronously listen to device status updates
    from the second Liconic biobank system via WebSocket. Maintains device status
    snapshots and coordinates with the message bus for event-driven processing.
    """
    url: str
    def __init__(self, uow, bus): #need uow to take biobankqueue and process new bus enqueues: 
        """
        Initialize the WebSocket client for the second Liconic biobank.
        
        Sets up the WebSocket connection URL, initializes device status snapshots for
        import/export/pick operations, and establishes references to the unit of work
        and message bus for event publishing.
        
        Args:
            uow: Unit of work providing access to biobank queue and MQTT publisher
            bus: Message bus actor reference for publishing status events
        """
        super().__init__()
        websocket.enableTrace(True)
        conf = config.configfile["dev"]["liconicapi2"]
        self.url = f'ws://{conf["hostname"]}:{conf["port"]}/stcdriver/eventsws'
        self.imp_status = None
        self.exp_status = None
        self.pick_status = None
        self.status = 1 #helps soft-force cmds to run one at a time 
        self.uow = uow
        self.bus = bus
        self.hrtbeat = 0
    
    def start_ws(self):
        """
        Connects to the websocket, listens for messages, 
        processes device status updates, and sends heartbeat/status events 
        to the message bus. Handles reconnection on errors.
        """
        logger.info("starting web socket")
        logger.info(f"ws for server2 starting at: {threading.current_thread()}")
        while True:
            try:    
                logger.info(self.url)                
                with connect(self.url) as websocket:
                    while True:                        
                        #running web socket recv with timeout: no msg received in timeout === exception
                        try:        
                            #we will send a mqtt message right before receiving a new message or timeout
                            self.hrtbeat = self.hrtbeat + 1 if self.hrtbeat < 1000000 else 1
                            self.uow.spblistener.publish_heartbeat_dev(self.hrtbeat, 2)            
                            #will now read or wait 2 seconds for new message
                            message = json.loads(websocket.recv(timeout = 2))
                            # logger.info(message)
                        except Exception as e: #if no messages received yet, should we rerun?
                            #logger.warning(e)
                            #logger.warning("No messages received")
                            nextjob = self.uow.biobankqueue.check_job()
                            if nextjob is not None:
                                if isinstance(nextjob, commands.ImportCommand):
                                    message = self.imp_status
                                elif isinstance(nextjob, commands.ExportCommand):
                                    message = self.exp_status
                                elif isinstance(nextjob, commands.PickCommand):
                                    message = self.pick_status
                                else:
                                    logger.warning("Invalid command added to queue. should not happen")
                                    continue
                            else:
                                #handling web resources for job statuses
                                self.bus.tell(events.BiobankJobStatus(hostname = 2))
                                continue
                            pass
                        
                        # #TESTING NEW CODE FOR BUGS
                        # if self.heartbeat % 4 == 0:
                        #     message = {'Level': True }
                        id = None
                        if message != None:
                            if "Device" in message:
                                id = message["Device"]["id"]
                                if 'error' in message["Device"] and message["Device"]["error"] != 0:
                                    #TODO: what to do when getting a liconic error from ws
                                    logger.warning("ERROR FOUND IN LICONIC WHILE RUNNING SIMULATED CMD. MUST BE HANDLED BY USER")
                            elif any(key in message for key in ["Shovel", "Level", "Xfer"]): # re.search(r"\b(Shovel|Level|Xfer)\b", message, re.IGNORECASE):#"Shovel" in message or "Level" or "Xfer" in message:
                                logger.warning(f"RECEIVED a known non-device websocket message: {message}")
                                continue
                            else:
                                logger.warning(f"RECEIVED an unrecognized websocket message: {message}")
                                                
                                                
                        #TODO: lets keep the status msg of other fields IF there was an existing one before this one
                        
                                                                    
                        #TODO: lets keep the status msg of other fields IF there was an existing one before this one
                        
                        #make hostname 1 as 2nd web socket class will be for 2nd biobank machine                    
                        status = events.BiobankStatusChange(device = id, init = message["Device"]["init"] if "init" in message["Device"] else None \
                                , busy = message["Device"]["busy"] if "busy" in message["Device"] else None, ready = message["Device"]["ready"] if "ready" in message["Device"] else None, \
                                    disabled = message["Device"]["disabled"] if "disabled" in message["Device"] else None \
                                    , error = message["Device"]["error"] if 'error' in message["Device"] else None \
                                        , door = message["Device"]["door"] if 'door' in message["Device"] else None, hostname = 2 ) #hostname = 1 for first server, 2 for 2nd web socket
                        
                         #syncing up old message data with newly updated information from ws
                        if id == "Interface21":
                            # message = self.update_missing_data(message, self.imp_status)
                            # logger.info(message)
                            self.imp_status = message
                        elif id == "Storage21":
                            # message = self.update_missing_data(message, self.exp_status)
                            # logger.info(message)
                            self.exp_status = message
                        elif id == "TubePicker21":
                            # message = self.update_missing_data(message, self.pick_status)
                            # logger.info(message)
                            self.pick_status = message
                        
                        self.bus.tell(status)
                        #handling web resources for job statuses
                        self.bus.tell(events.BiobankJobStatus(hostname = 2))
                        
                        print(f"RECEIVED: {message}")
                        
                    #this exception should only raise when inner while loop breaks due to error received
                    # from command being sent
            except ConnectionError as e: #happens if tomcat server is not on
                logger.warning("System TTSLWNPR149071: " + e)
                time.sleep(3)
                continue
            except Exception as e:
                logger.warning(e)
                traceback.print_exc()
                break
        time.sleep(1)
        ic("starting start_ws again as error occured..")
        self.start_ws()
    