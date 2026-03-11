#from biobank.adapters.mqtt_eventpublisher import HiveMQTTClient
#import paho.mqtt.client as mqtt
from loguru import logger
import threading
from threading import Thread
import pykka
from unsbiobank.service_layer import handlers, unit_of_work, messagebus, config
from unsbiobank.domain import events, commands, util
import time
from mqtt_spb_wrapper import MqttSpbEntityEdgeNodeWithDevices, SpbPayloadParser, MqttSpbEntityEdgeNode, MqttSpbEntityDevice, MqttSpbEntityScada
import datetime
import json
from dataclasses import asdict
from icecream import ic
import funcy
import time
import os

def is_json_string(s):
    try:
        json.loads(s)
        return True
    except (ValueError, TypeError):
        return False
    
#Subscribing for messages to MQTT HiveMQ using the REDIS style connector 
class HiveMQSubscribe():

    def __init__(self, broker_address, port, development = True, bus = None):
        """
        Initializes the MQTT subscriber, sets up device objects, 
        configures command/data values, and connects event handlers. 
        Prepares the MQTT edge node and devices for communication and 
        starts the main run loop.
        """
        super().__init__()
        self.conf = config.create_config() #config.configfile["dev"] #TODO: change depending on where application is placed
        self.needrebirth = False
        self.app = MqttSpbEntityEdgeNodeWithDevices(spb_group_name = self.conf["mqtt_redis"]["group_name"],
                               spb_eon_name = self.conf["mqtt_redis"]["edge_node"],
                               debug_info = True, include_spb_rebirth=True) #debug is true
        #TODO: first attempt to use local dev side to pick up event listener information 
        # from eksdev and send it to handlers for job statuses as replacement
        if os.getenv("FLASK_ENV") == "local":
            self.devconf = config.configfile["dev"]
            self.dev_evtlistener = MqttSpbEntityDevice(self.devconf["mqtt_redis"]["group_name"], \
                    self.devconf["mqtt_redis"]["edge_node"], \
                        "EventListener", debug = False)
            self.dev_evtlistener.on_message = self.evt_listener_on_message
            self.dev_evtlistener.on_command = self.evt_listener_on_message
            # self.dev_evtlistener.on_connect = self.on_connect
        
        #setting up cmds/data values for edge node and scada entities
        self.app.commands.set_value("STXRequest", "{}", spb_data_type=12)
        self.app.commands.set_value("Node Control/Rebirth", False)
        #self.app.edgenode.data.set_value("STXRequest", "{}", spb_data_type = 12)
        
        #assign list of devices under the edge node app:
        self.devices = ["TTLSWNPR149153", "TTLSWNPR149071", "Interface11", "Storage11", "TubePicker11", "Interface12", "Storage12", "TubePicker12", \
            "Lift", "Interface21", "Storage21", "TubePicker21", "Interface22", "Storage22", "TubePicker22", "EventListener"]

        #setattr(x, 'foo', 123) is equivalent to x.foo = 123
        #filling in class variables based on self.device list and adding it to self.app's devices
        for device in self.devices:
            
            if "TTLS" in device: #devices for Liconic host metadata
                setattr(self, device, MqttSpbEntityDevice(self.conf["mqtt_redis"]["group_name"], \
                    self.conf["mqtt_redis"]["edge_node"], \
                        device, debug = False))
                tmpdev = getattr(self, device)
                for title in ["CmdResponse", "Heartbeat", "Queue_Length", "Plate_In_Use", "Current_Job", "Current_Job_Status", "Last_Completed_Job", "Next_Job", "Last_Failed_Job", "EventListener"]:
                    tmpdev.data.set_value(title, str("None"))
            elif "EventListener" in device:
                setattr(self, device, MqttSpbEntityDevice(self.conf["mqtt_redis"]["group_name"], \
                    self.conf["mqtt_redis"]["edge_node"], \
                        device, debug = False))
                tmpdev = getattr(self, device)
                tmpdev.data.set_value("POST_Msg", "None")
                tmpdev.data.set_value("POST_Msg_sim071", "None")
            else: #devices for Liconic devices
                setattr(self, device.lower(), MqttSpbEntityDevice(self.conf["mqtt_redis"]["group_name"], \
                    self.conf["mqtt_redis"]["edge_node"], \
                        device, debug = False))
                tmpdev = getattr(self, device.lower())
                for item in ["init", "busy", "ready", "error", "door", "disabled"]:
                    if item in ["device"]: #for tags with tag statuses
                        tmpdev.data.set_value(item, "")
                    else: #covering float/int values
                        tmpdev.data.set_value(item, 0)
            #add one device at a time
            self.app.add_device(tmpdev)
        
        #only using this to simulate NCMD messages for pytests/development
        self.devscada = MqttSpbEntityScada(self.conf["mqtt_redis"]["group_name"], \
            "devscada")
        self.devscada.commands.set_value("unsbiobank", { })
        
        #TODO: web socket information to be published as DDATA make a new setup for that
        #TODO: we will need to figure out how to send specific information per device as DDATA
        # some devices need to be made per biobank to cover interface 11, storage 11, etc
        #setting up command/data/attribute metrics for messages
        
        self.app.on_connect = self.on_connect
        self.app.on_message = self.on_message
        self.app.on_command = self.on_command
        self.app.on_disconnect = self.on_disconnect
        self.bus = bus
        logger.info("initializing MQTT subscriber")
            
        # Create the parser for messages from spB entity object - namespace/group_id/message_type/edge_node_id/[device_id]        
        self.DECODE_PAYLOAD = True #enable/disable payload
        self._payload_parser = SpbPayloadParser()
        self.run()
    
    #DO NOT use this function in production. only in dev to check for bdseq or seq!
    def preview_birth(self, node):
        """
        For development only. Serializes and deserializes a 
        node's birth payload to preview its structure and logs the result.
        """
        logger.info(node.deserialize_payload_birth(node.serialize_payload_birth()))
        return
    
    def connect_all_nodes(self):
        """
        Attempts to connect the main edge node and SCADA node 
        to the MQTT broker, retrying until both are connected.
        """
        _connected = []
        while not _connected:
            _connected.append( self.app.connect(self.conf["mqtt_redis"]["hostname"], self.conf["mqtt_redis"]["port"],  self.conf["mqtt_redis"]["username"],  self.conf["mqtt_redis"]["password"], timeout = 60) )
            _connected.append( self.devscada.connect(self.conf["mqtt_redis"]["hostname"], self.conf["mqtt_redis"]["port"],  self.conf["mqtt_redis"]["username"],  self.conf["mqtt_redis"]["password"]) )
            if os.getenv("FLASK_ENV") == "local":
                logger.info("Connecting to eksdev evt listener: ")
                _connected.append( self.dev_evtlistener.connect(self.devconf["mqtt_redis"]["hostname"], self.devconf["mqtt_redis"]["port"],  self.devconf["mqtt_redis"]["username"],  self.devconf["mqtt_redis"]["password"], skip_death=True) )
                # Subscribe to the DDATA topic for EventListener
                topic = f"spBv1.0/{self.devconf['mqtt_redis']['group_name']}/DDATA/{self.devconf['mqtt_redis']['edge_node']}/EventListener"
                self.dev_evtlistener._mqtt.subscribe(topic)
                logger.info(f"You are now subscribed to: {topic}")
            if False in _connected:
                _connected = []
                logger.warning("One or more devices is not connected yet. Trying agian")
                time.sleep(1)
    
    def run(self):
        """
        Starts the subscriber: connects all nodes, 
        publishes birth messages for the edge node and SCADA node, 
        and prepares for data exchange.
        """
        logger.info(f"initializing subscriber at: {threading.current_thread()}")               
        
        self.connect_all_nodes() 
        #TODO publishing app should also publish birth for any nodes underneath it   
        time.sleep(1)     
        self.app.publish_all_births()        
        self.devscada.publish_birth()
        time.sleep(1)
        # self.app.publish_data(send_all=True)
        
    def on_connect(self, rc):
        logger.info("You are subscribed to the MQTT broker")
        logger.info("Connected with result code " + str(rc))
        
    def on_disconnect(self, rc):
        logger.warning("Disconnecting from the SPB client:")
        
            
    # ---------------------------------------------------------------
    #     MQTT Subscriber functions
    # ---------------------------------------------------------------

    #TODO: use evt_listener_on_message for anything regarding local env for picking up
    # evt for processing
    #TODO: how to tell between sim1 and sim2 for hostname?
    def evt_listener_on_message(self, topic, msg):
        decodemsg = None
        hostdevice = None
        if self.DECODE_PAYLOAD:
            _data = msg if isinstance(msg, str) else json.dumps(msg) #covers dictionary cmds
            logger.info("RECEIVED PAYLOAD: \n" + datetime.datetime.utcnow().isoformat() + " " + str(topic) + "\n\t\t" + _data)
        if is_json_string(_data):
            #NOTE: tells which tag from metric to use based on most recent timestamp value
            metrics = json.loads(str(_data))['metrics']
            data = max(metrics, key=lambda x: x['timestamp'])['stringValue']
            #grabbing the actual msg sent from eksdev in the payload's data field
            decodemsg = str(json.loads(data)["data"]) 
            hostdevice = str(json.loads(data)["device"])
            # NOTE: tasks (convert xml to json, grab cmd id and answer's status/error msgs and pub to broker
            if 'STXRequest' in decodemsg:
                logger.info("detected event listener message")
                #logger.info(topic)                
                res_evt_listener = events.BiobankJobStatus(hostname=1 if hostdevice == "sim153" else 2, eventlistenermsg = decodemsg)
                self.bus.tell(res_evt_listener)
        
    #TODO: use this to process as ndata/ddata messages
    def on_message(self, topic, msg):   
        """
        Handles incoming MQTT messages. Processes NCMD messages, 
        triggers rebirth if needed, and logs/prints payloads for debugging.
        """     
        _data = ""
        logger.info(msg)
        # logger.info(str(topic))
        if str(topic) == "spBv1.0/"+self.conf["mqtt_redis"]["group_name"] + "/NCMD/unsbiobank":                
            cmds = msg["metrics"]
            # logger.info(cmds)
            rebirthcmd = funcy.first(funcy.where(cmds, name = "Node Control/Rebirth" ))
            ic(rebirthcmd)
            if rebirthcmd is not None and rebirthcmd["value"]:
                
                logger.info("Republishing node birth now: ")
                # logger.info(self.app.get_dictionary())
                self.needrebirth = True
                #TODO: attempting to leave birth system to wrapper
                self.app.publish_all_births()
                time.sleep(.6)
                #self.app.publish_data(send_all=True)
                self.needrebirth = False
                    
        if "NCMD" in str(topic): #prevents double handling since ncmds go thru message and commands
            return None
        
        if self.DECODE_PAYLOAD:
            _data = msg if isinstance(msg, str) else json.dumps(msg) #covers dictionary cmds
            logger.info("RECEIVED PAYLOAD: \n" + datetime.datetime.utcnow().isoformat() + " " + str(topic) + "\n\t\t" + _data)
        
        decodemsg = str(_data)
        #commenting out handle_message since NCMDs go to both on message and on command..
        #self.handle_message(decodemsg, False)
    
    #TODO: take ncmd/dcmd requests from Hivemq (use for moving into bus/events.py)
    #TODO: find a way to write back to ndata for stxrequest
    def on_command(self, payload):
        """
        Handles incoming command messages. Parses the command, 
        determines its type (store, retrieve, pick), and dispatches 
        the appropriate event to the message bus.
        """
        logger.info(f"Received CMD: {payload}")
        for cmd in payload['metrics']:
            name = cmd["name"]
            msg = cmd["value"]
            
            if name == "STXRequest" and msg:
                logger.info(f"Handling message: {msg}")
                logger.info(f"subscriber handler starting at: {threading.current_thread()}")
                msgcompact = ''.join(str(msg).split()).lower()
                    
                #need to figure out how to determine MQTT request to event request type:
                while self.needrebirth:
                    time.sleep(.3)
                logger.info("creating new request event for handling")
                if  'storeplate' in msgcompact: #import one plate
                    self.bus.tell(events.ImportRequest(None, None, []).from_json(json.loads(msg)))
                    #self.bus.handle(events.ImportRequest(None, None, []).from_json(msg))
                elif 'retrieveplate' in msgcompact: #export one plate
                    self.bus.tell(events.ExportRequest(None, None).from_json(json.loads(msg)))
                elif 'picktube' in msgcompact:
                    self.bus.tell(events.PickRequest().from_json(json.loads(msg)))
                elif 'multipick' in msgcompact:
                    self.bus.tell(events.MultiPickRequest().from_json(json.loads(msg)))
                else:
                    logger.info("no command found, skipping handling msg - ")
                return
        
    # ---------------------------------------------------------------
    #     MQTT Publisher functions
    # ---------------------------------------------------------------  
    
    # publishing responses back to hivemq as DDATA
    def publish_response(self, msg, device = None):
        """
        Publishes a response message to a specific device (by device number), 
        updating its data and sending it to the broker.
        """
        #self.app.data.set_value("CmdResponse", msg)
        if device == 1:
            self.TTLSWNPR149153.data.set_value("CmdResponse", msg)
            self.TTLSWNPR149153.publish_data(send_all = True)
        elif device == 2:
            self.TTLSWNPR149071.data.set_value("CmdResponse", msg)
            self.TTLSWNPR149071.publish_data(send_all = True)
        else:
            logger.error("Issue handling response. This should not happen.")
            return 
        
    #TODO: create publisher function for whole event listener msgs in dev/prod deploy instances        
    def publish_event_listener_msg(self, msg, device = None):
        logger.info(msg)
        #TODO: find a better fail case for msg
        if not msg == None:
            if device == "sim153":
                self.EventListener.data.set_value("POST_Msg", msg)
                self.EventListener.publish_data(send_all = True)
            elif device == "sim071":
                self.EventListener.data.set_value("POST_Msg_sim071", msg)
                self.EventListener.publish_data(send_all = True)
            else:
                logger.error("Improper device chosen.  Either add a new endpoint for receiving or check on the msg being sent!")
        else:
            logger.error("Event Listener publish was not executed. This should not happen.")
        return 
        
    
    
    def publish_device_status(self, evt: events.BiobankStatusChange, device = None):
        """
        Publishes the status of a device based on a BiobankStatusChange event. 
        Updates device data fields and publishes the new status.
        """
        dict = asdict(evt) 
        for key, val in dict.items(): 
            if str(key) not in ["device", "hostname"]: 
            #if key != "device" or key != "hostname":
                equip = getattr(self, evt.device.lower()) #getting self.<device> variable
                if equip is not None:
                    
                    if not evt.ready == None and ("Interface" in evt.device or "Storage" in evt.device or "TubePicker" in evt.device):
                        d = equip.get_dictionary()
                        # logger.info(d)
                        #NOTE: extra functionality to use web resources to tell status of currently running job
                        #NOTE: commenting this out to test out new code with publish_job_status for GET requests
                        # for datatag in d["data"]:
                        #     if "name" in datatag and datatag["name"] == "ready":
                        #         if device == 1:
                        #             sys_device = self.TTLSWNPR149153
                        #         elif device == 2:
                        #             sys_device = self.TTLSWNPR149071
                        #         else:
                        #             logger.warning("Wrong device sent in code. This should not happen:")
                        #         #sys_device = getattr(self, "liconicapi" + str(device)) #gets liconicapi1/2
                        #         prev = datatag["value"] #if busy is 0, done/free is 1
                        #         if evt.ready == 1 and prev == 0:
                        #             sys_device.data.set_value("Current_Job_Status", "Success")
                        #             # logger.info(sys_device.data.get_value("Current_Job"))
                        #             #TODO: may have to remove below line as web socket gives false positive completions
                        #             # sys_device.data.set_value("Last_Completed_Job", sys_device.data.get_value("Current_Job"))
                        #         elif evt.ready == 0 and prev == 1:
                        #             sys_device.data.set_value("Current_Job_Status", "Busy")
                        #         elif evt.ready == 1 and prev == 1:
                        #             sys_device.data.set_value("Current_Job_Status", "Waiting for Job")
                        #             #sys_device.publish_data(send_all=True)
                        #             continue
                        #         elif evt.ready == 0 and prev == 0:
                        #             # logger.info(prev)
                        #             # logger.info(evt.ready)
                        #             sys_device.data.set_value("Current_Job_Status", "Waiting to complete job")
                        #         else: #TODO only happens when evt.ready is None 
                        #             break
                        #         while self.needrebirth:
                        #             time.sleep(.2)
                        #         sys_device.publish_data(send_all=True)
                        #         time.sleep(.1)
                    
                    equip.data.set_value(key, val, spb_data_type = 4)
                while self.needrebirth:
                    time.sleep(.2)
                equip.publish_data(send_all = True)
                
    def publish_job_status(self, hostname, jsonmsg, eventlistener = False):
        # logger.info("Publishing Job statuses here: ")
        """
        Publishes the current job status for a device, 
        updating job-related fields based on job information in a JSON message.
        Checks if current job is running via existence in the web response, 
        or else, status is finished/not running.
        """
        # find if current job is running via existence in the web response 
        # else, status is finished/not running
        if not self.needrebirth:
            if hostname == 1:
                sys_device = self.TTLSWNPR149153
            elif hostname == 2:
                sys_device = self.TTLSWNPR149071
            else:            
                logger.warning("Incorrectly set hostname. This should not happen")
                return
            curjob = str(sys_device.data.get_value("Current_Job"))
            
            #logger.info(json.loads(jsonmsg)['sys']['jobs']['job'])
            # jobids=[]
            # if not json.loads(jsonmsg)['sys']['jobs']== None:
            #     logger.info(json.loads(jsonmsg)['sys']['jobs']['job'].items())
            #     for id, value in json.loads(jsonmsg)['sys']['jobs']['job'].items():
            #         logger.info(id)
            #         logger.info(value)
            #         if "@uid" == id:
            #             jobids.append(value)
            #for some reason this below code does NOT work when both simulators are not on, use above
            #code in case the prod just keeps crashing out
            msgstr = json.loads(jsonmsg)
            
            # TODO: create event listener parser for job statuses (override job scheduler GET with this?)
            if eventlistener:
                logger.info(msgstr)
                #check for minimum requirements: job status
                evt_msg = msgstr['STXRequest']
                idcmd = evt_msg['Command']['ID']
                logger.info(f"CMD ID: {idcmd}")
                id_status = evt_msg['Command']['Status']
                logger.info(f"CMD Status: {id_status}")
                if id_status.lower() == "done" or id_status.lower() == "exported" or id_status.lower() == "completed":
                    #"done" marks import being done, "exported" for exports, and "completed" for pick job
                    if curjob == "None":
                        curjob = json.dumps({"RackBarcode": evt_msg["Plates"]["Plate"]["PlateBarcode"], "JobID": evt_msg["Command"]["ID"],
                                      "status": id_status})
                    sys_device.data.set_value("Last_Completed_Job", curjob)
                    sys_device.data.set_value("Current_Job_Status", "None")
                    sys_device.data.set_value("Current_Job", "None")
                elif (str(sys_device.data.get_value("Last_Completed_Job")) == idcmd) or (idcmd in str(sys_device.data.get_value("Last_Completed_Job"))):
                    # if the DONE job ends up being set back to Running state:
                    logger.warning("Reverting last completed job to current job!")
                    sys_device.data.set_value("Last_Completed_Job", "None")
                elif id_status.lower() == "cancelled":
                    logger.warning("received a status of cancelled from current job.")
                    sys_device.data.set_value(
                        "Last_Failed_Job",
                        json.dumps({**json.loads(curjob), "status": id_status}),
                    )
                    sys_device.data.set_value("Current_Job", "None")
                else:
                    # if job is still not done yet and needs to update current status
                    logger.warning("Event Listener message showing current job is not done yet.  Please check logs to verify!!")
                    sys_device.data.set_value("Current_Job_Status", id_status)
                    if "Plates" in evt_msg:
                        #NOTE: we do this part manually in the case that the second task provides a different plate for the same job cmd
                        curjob_msg = json.dumps({"RackBarcode": evt_msg["Plates"]["Plate"]["PlateBarcode"], "JobID": evt_msg["Command"]["ID"],
                                      "status": id_status})
                    else: #NOTE: if rckbcr does not exist in the evt listener msg:
                        curjob_msg = curjob
                    sys_device.data.set_value("Current_Job", curjob_msg)
                #check for extra items like plates/tubes
            
            
            #logger.info(msgstr)
            #NOTE: initial attempt at changing our GET requests' logic for job metadata
            else:
                #TODO: REMOVE return after finishing tests on event listener over functionality of GET APIs
                return
                # if msgstr['sys']['jobs']:
                #     # logger.info(jsonmsg)        
                #     #NOTE: grabs the list of job id's if msg's joblist is a list, else grab the single job's uid
                #     #grab list of job dictionaries
                #     if not isinstance (msgstr['sys']['jobs']['job'], dict):
                #         jobids = [job["@uid"] for job in msgstr['sys']['jobs']['job'] ]
                #         joblist = [job for job in msgstr['sys']['jobs']['job']]
                #     else:
                #         jobids = [ msgstr['sys']['jobs']['job']['@uid'] ]
                #         joblist = [msgstr['sys']['jobs']['job']]
                #     #logger.info(joblist)
                #     #logger.info(curjob)
                #     #joblist = [job for job in msgstr['sys']['jobs']['job']]
                #     found = False #used for checking is search for curjob succeeded
                #     for job in joblist:
                #         #logger.info(job)
                #         if curjob in job['@uid']:
                #             found = True
                #             tasks = job["tasks"]
                #             #logger.info(tasks)
                #             if isinstance(tasks, list):
                #                 logger.info(f"found the tasks is a list.{tasks}")
                #                 sys_device.data.set_value("Current_Job_Status", str(tasks[-1]['@cstat']))
                #             else:
                #                 logger.info(f"The status is: {str(tasks['@cstat'])}")
                #                 sys_device.data.set_value("Current_Job_Status", str(tasks['@cstat']))
                #         else: #when current job running is not seen in the scheduler anymore, consider complete
                #             continue
                #             #BUG: after checking job after a found job, makes current job none
                #     if not found:
                #         # if hostname == 2:
                #         #     logger.info("job should be finished")
                #         sys_device.data.set_value("Current_Job_Status", "Completed / Waiting for Next Job")
                #         #if not curjob == "None":
                #         #   sys_device.data.set_value("Last_Completed_Job", curjob)
                #         # logger.info(jobids)
                #         sys_device.data.set_value("Last_Completed_Job", curjob)
                #         time.sleep(.5)
                #         sys_device.data.set_value("Current_Job", "None")
                        
            sys_device.publish_data(send_all=True)
            
            #NOTE: this was replaced by the code above for scheduler GET APIs
            # if msgstr['sys']['jobs']:
            #     # logger.info(jsonmsg)
            #     if not isinstance (msgstr['sys']['jobs']['job'], dict):
            #         jobids = [job["@uid"] for job in msgstr['sys']['jobs']['job'] ]
            #     else:
            #         jobids = [ msgstr['sys']['jobs']['job']['@uid'] ]
            #         #if "@uid" in json.loads(jsonmsg)["sys"]["jobs"]["job"] else [job["@id"] for job in json.loads(jsonmsg)["sys"]["jobs"]["job"] ]
            #     #logger.info(jobids)
                
            #     if curjob in jobids:
            #         #logger.info(msgstr)
            #         logger.info("found matching job. Job currently running")
            #         sys_device.data.set_value("Current_Job_Status", "Running")
            #     else:
            #         sys_device.data.set_value("Current_Job_Status", "Completed / Waiting for Next Job")
            #         if not curjob == "None":
            #             logger.info(jobids)
            #             sys_device.data.set_value("Last_Completed_Job", curjob)
            #         sys_device.data.set_value("Current_Job", "None")
                    
                # sys_device.publish_data(send_all=True)
                
        
    def publish_latest_error(self, jsonmsg, hostname):        
        """
        Publishes the latest error message to the appropriate device, 
        updating its data and sending it to the broker
        """
        if not self.needrebirth:
            if hostname == 1:
                sys_dev = self.TTLSWNPR149153
            elif hostname == 2:
                sys_dev = self.TTLSWNPR149071
            else:
                logger.error("Hostname not set up correctly. This should not happen")
                return
            sys_dev.data.set_value("Last_Failed_Job", jsonmsg)
            sys_dev.publish_data(send_all=True)
    
    def publish_custom_cmd(self, msg):
        """
        Publishes a custom command to the SCADA node for the edge node.
        """
        self.devscada.publish_command_edge_node(self.conf["mqtt_redis"]["edge_node"], msg)  
        
    def publish_heartbeat_dev(self, ctr, device):
        """
        Publishes a heartbeat value to a device, 
        updating its data and sending it to the broker.
        """
        if not self.needrebirth:
        #if self.app.is_birth_published:
            if device == 1:
                self.TTLSWNPR149153.data.set_value("Heartbeat", str(ctr))
                # self.preview_birth(self.liconicapi1)
                self.TTLSWNPR149153.publish_data(send_all = True)
            elif device == 2:
                self.TTLSWNPR149071.data.set_value("Heartbeat", str(ctr))
                self.TTLSWNPR149071.publish_data(send_all = True)
            else:
                logger.error("Incorrect device chosen.  This should not happen!")
            return
     
    def publish_queue_data(self, queuelen, device, jobid, nextjob, platebcr=None):
        """
        Publishes queue-related data (queue length, current job, next job) 
        to a device       
        """
        logger.info(f"updating queue data on device: {device}")
        curr_job = { "RackBarcode": platebcr, "JobID": jobid}
        if device == 1: #for .5ml plttype commands
            self.TTLSWNPR149153.data.set_value("Queue_Length", str(queuelen))
            self.TTLSWNPR149153.data.set_value("Current_Job", json.dumps(curr_job))
            self.TTLSWNPR149153.data.set_value("Next_Job", nextjob)
            self.TTLSWNPR149153.data.set_value("Plate_In_Use", f"Plate: {platebcr}; {jobid}")
            self.TTLSWNPR149153.publish_data(send_all = True)
        elif device == 2: #for 1.9ml plttype commands
            self.TTLSWNPR149071.data.set_value("Queue_Length", str(queuelen))
            self.TTLSWNPR149071.data.set_value("Current_Job", json.dumps(curr_job))
            self.TTLSWNPR149071.data.set_value("Next_Job", nextjob)
            self.TTLSWNPR149071.data.set_value("Plate_In_Use", f"Plate: {platebcr}; {jobid}")
            #self.liconicapi2.data.set_value("Current_Job", util.nearest_second()) #TODO: do we want the jobid for last job OR the time it was sent?
            self.TTLSWNPR149071.publish_data(send_all = True)
        else:
            logger.error("Incorrect hostname set! Should not happen.")
        
    #-----------------------------    
    #NOTE Partition mappings (use util.Partition.from_string(<friendly name, replace "_" with " ">))
    # friendly name = "actual string of partition"
    # STORAGE_1 = "Storage1"
    # STORAGE_21 = "Test_21"
    # STORAGE_22 = "Test_22"
    # INTERFACE_1 = "Interface11"
    # INTERFACE_2 = "Interface21"
    #NOTE: these friendly names can be changed in util.py as needed
    #-----------------------------      
        
    # publishing NCMD data messages
    def publish_spb_import(self):
        """
        Publishes a sample "StorePlate" command to the SCADA node, simulating an import operation.
        
        Test case: Import tubes for multipick testing
        """
        #NOTE: on TbBCR, assume that the tube barcodes use a Ax: prefix to indicate the well field of the tube
        
        # json_struct = {
        #     "STXRequest": json.dumps({
        #         "Command": {
        #             "Cmd": "StorePlate",
        #             "User": "PMPDBiobank_user",
        #             "Partition": f"{util.Partition.from_string('Storage 1')}",
        #             "Transferstation": "1"
        #         },
        #         "Plates": [
        #             {
        #                 "RckBCR": "MPFULL05_A",
        #                 "PltMat": "Serum",
        #                 "PltTPos": [
        #                     {"PX": "1", "PY": "1", "PYA": "A", "PTV": "1", "TbBCR": "A1:MPFULL05_1"},
        #                     {"PX": "2", "PY": "1", "PYA": "A", "PTV": "1", "TbBCR": "A2:MPFULL05_2"},
        #                     {"PX": "3", "PY": "1", "PYA": "A", "PTV": "1", "TbBCR": "A3:MPFULL05_3"}
        #                 ],
        #                 "PltType": "0.5ml"
        #             }
        #         ]
        #     })
        # }

        # === MULTIPICK TEST: 1.9ml tubes (MPTEST19A, MPTEST19B) to Storage 21 ===
        json_struct = {
            "STXRequest": json.dumps({
                "Command": {
                    "Cmd": "StorePlate", 
                    "User": "PMPDBiobank_user",
                    "Partition": f"{util.Partition.from_string('Storage 1')}", #"Storage1",
                    "Transferstation": "1",
                    "Parameters": [{
                        "Parameter": "No Barcode", 
                    }]
                },
                "Plates": [
                    {
                    "RckBCR": "009040empty", # defaulted as 2D and is mandatory
                    "PltMat": "Serum",
                    "PltTPos": [{
                        #NOTE: for importing empty plates, keep the first json struct, just remove TbBCR
                        "PX": "1",
                        "PY": "1",
                        "PYA": "A",
                        "PTV": "1",
                        "TbBCR": "A1:TB001", # add optional tube sample for 1D barcode (PMN#)
                        "SmpBCR": "PMN00001",
                        "TbM": "REGN12345"
                    },
                    #             {
                    #     "PX": "1",
                    #     "PY": "2",
                    #     "PYA": "A",
                    #     "PTV": "1",
                    #     "TbBCR": "A1:009010test2"
                    # },
                    #             {
                    #     "PX": "1",
                    #     "PY": "3",
                    #     "PYA": "A",
                    #     "PTV": "1",
                    #     "TbBCR": "A1:009010test2"
                    # }
                    ],
                    "PltType": "0.5ml"
                }
                ]
            })
        }

        logger.info(f"Importing plate via publish_spb_import: {json_struct}")
        self.devscada.send_commands(eon_name = self.conf["mqtt_redis"]["edge_node"], commands = json_struct)
    
    def publish_spb_export(self):
        """
        Publishes a sample "RetrievePlate" command to the SCADA node, simulating an export operation.
        """
        json_struct = {
            "STXRequest": json.dumps({
                "Command": {
                    "Cmd": "RetrievePlate",
                    "User": "PMPDBiobank_user",
                    "Transferstation": "1",
                    "PltType": "1.9ml", #"1.9ml" for second floor sim, #"0.5ml for first floor sim", 
                    "Parameters": [{
                        "Parameter": "Target Partition",
                        "Value": f"{util.Partition.from_string('Storage 21')}"
                    }]
                },
                "Plates": {
                    "RckBCR": "00900941"
                }
            })
            }      
        
        self.devscada.send_commands(eon_name = self.conf["mqtt_redis"]["edge_node"], commands = json_struct)
    
    def publish_spb_pick(self):
        """
        Publishes a sample "PickTubes" command to the SCADA node, simulating a tube picking operation.
        """
        json_struct = {
            "STXRequest": json.dumps({
                "Command": {
                    "Cmd": "PickTubes",
                    "User": "PMPDBiobank_user",
                    "PltType" : "0.5ml",  
                    "Parameters": [{
                        "Parameter": "Target Partition",
                        "Value": f"{util.Partition.from_string('Interface 1')}"#"Interface11"
                    },
                    {
                        "Parameter": "Source Partition",
                        "Value": f"{util.Partition.from_string('Storage 1')}"#"Storage1" #"Test_21"
                    }#,
                    # {
                    #     "Parameter": "Consolidation" #consolidation might end the pick job and start a new job 
                    # }
                    ]
                },
                "Tubes": [{
                        "Tube": "009010test1",
                        "RckBCR": "00900944", #rack bcr where tube MOVES to
                        # "PltTPos": {
                        #     "PX": "1",
                        #     "PY": "2",
                        #     "PYA": "A"
                        # },
                        "PltType": "0.5ml"
                    }
                    ]
            })
        }
        
        self.devscada.send_commands(eon_name = self.conf["mqtt_redis"]["edge_node"], commands = json_struct)
    
    def publish_spb_multi_pick(self, target="Interface1"):
        """
        Publishes a MultiPick command to pick tubes from multiple plate types.
        
        Input format (inner JSON structure):
        {
            "Cmd": "MultiPick",  # Required for routing
            "1.9": ["tube_barcode1", "tube_barcode2"],  # 1.9ml tubes
            "0.5": ["tube_barcode3", "tube_barcode4"],  # 0.5ml tubes  
            "target": "Interface1",  # Required destination
            "User": "username",  # Optional, defaults to PMPDBiobank_user
            "source_partition": "Storage1"  # Optional, uses default based on plate type if not provided
        }
        
        Args:
            target: Destination location for picked tubes (default: "Interface1").
                    Accepts generic names ("Interface1", "Interface2") which are
                    translated by the handler, or fully qualified names
                    ("Interface11", "Interface21", "Storage11", etc.).
        
        The handler will create separate pick requests for each plate type (1.9ml and 0.5ml)
        and queue them appropriately to the respective biobank hosts.
        """
        # Wrap the multi-pick data in STXRequest format for MQTT routing
        # The "Cmd": "MultiPick" field is required for on_command() to route correctly
        # 0.5ml tubes (T05_1-3 from PLT05_TEST) already exist in 153 simulator
        # 1.9ml tubes (MPTEST19A, MPTEST19B) need to be imported first via publish_spb_import()
        json_struct = {
            "STXRequest": json.dumps({
                "Cmd": "MultiPick",
                "1.9": ["MPFULL19_1", "MPFULL19_2"], 
                "0.5": ["MPFULL05_1", "MPFULL05_2"], 
                "target": target,
                "User": "PMPDBiobank_user"
            })
        }
        
        logger.info("Publishing multi-pick command: 5 tubes (3x 1.9ml, 2x 0.5ml) to Interface1")
        self.devscada.send_commands(eon_name=self.conf["mqtt_redis"]["edge_node"], commands=json_struct)

#clientsub = HiveMQSubscribe("tarpmpduns04d", 1883)
