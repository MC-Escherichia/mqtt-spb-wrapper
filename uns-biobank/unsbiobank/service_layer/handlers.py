from loguru import logger
from dataclasses import asdict
from unsbiobank.service_layer import unit_of_work
from unsbiobank.domain import commands, events, model, util
import sys
from icecream import ic
from unsbiobank.adapters.inventory import LiconicInventoryAdapter
import json
import hashlib

#---------------------------------------#
#-----------Helper Functions------------#
#---------------------------------------#

def _enforce_max_jobid_length(jobid: str, max_len: int = 50) -> str:
    """
    Enforce maximum job ID length while preserving uniqueness.
    
    Job IDs have a maximum character limit (typically 50 chars for biobank API).
    If the jobid exceeds max_len, use a hash-based approach to create a unique
    short identifier that preserves the timestamp and userid while encoding the
    uniqueness information in a compact hash.
    
    For multipick requests, this ensures that chunk1, chunk2, plate1.9, plate0.5,
    etc. all remain uniquely identifiable even after truncation.
    
    Args:
        jobid: The job ID string to check/truncate
        max_len: Maximum allowed length (default: 50)
    
    Returns:
        The jobid if short enough, or a hash-based truncated version preserving uniqueness
    """
    if len(jobid) > max_len:
        # Structure: {timestamp}_Pick_{userid}_{correlation_id}
        # Extract the base (timestamp + Pick + userid) to keep
        parts = jobid.split('_Pick_')
        if len(parts) == 2:
            timestamp = parts[0]  # e.g., "02262026_192626"
            rest = parts[1]       # e.g., "PMPDBiobank_user_02262026_192626_MultiPick_PMPDBiobank_user_1.9_chunk1"
            
            # Try to extract userid (typically before any timestamp in correlation_id)
            userid_parts = rest.split('_')
            userid = userid_parts[0] if userid_parts else rest
            
            # Create a hash of the full jobid to ensure uniqueness
            # Using first 10 chars of hex hash = 40 bits of entropy (very low collision probability)
            full_hash = hashlib.md5(jobid.encode()).hexdigest()[:10]
            
            # Reconstruct: TIMESTAMP_Pick_USERID_HASH
            # This preserves temporal ordering and user identification while using hash for uniqueness
            reconstructed = f"{timestamp}_Pick_{userid}_{full_hash}"
            
            if len(reconstructed) <= max_len:
                logger.warning(f"Job ID truncated with hash to preserve uniqueness. Original: '{jobid}' ({len(jobid)} chars) -> '{reconstructed}' ({len(reconstructed)} chars)")
                return reconstructed
        
        # Fallback: simple truncation (shouldn't reach here with above logic)
        truncated = jobid[:max_len]
        logger.warning(f"Job ID exceeded {max_len} chars and was truncated (fallback). Original: '{jobid}' ({len(jobid)} chars) -> Truncated: '{truncated}'")
        return truncated
    return jobid

def create_and_queue_pick_command(
    userid: str,
    tubes: list,
    parameters: list,
    plate_type: str,
    uow: unit_of_work.AbstractUnitOfWork,
    partition: str = None,
    correlation_id: str = None,
    source_partition: str = None,
    target_interface: str = None,
    sequence_num: int = None
) -> commands.PickCommand:
    """
    Helper function to create and enqueue a PickCommand.
    
    Args:
        userid: User ID requesting the pick
        tubes: List of tube barcodes (strings) or tube dicts to pick
        parameters: Additional parameters for the pick
        plate_type: Plate type ("1.9", "0.5", "1.9ml", or "0.5ml")
        uow: Unit of work for database operations
        partition: Optional partition identifier
        correlation_id: Optional correlation ID for tracking
        source_partition: Optional user-specified source partition (uses default if None)
        target_interface: Target interface for empty plate lookup (e.g., Interface11, Interface21)
        sequence_num: Optional sequence number for multipick requests to ensure uniqueness
    
    Returns:
        The created PickCommand
    """
    if sequence_num is not None:
        # For multipick: use sequence number instead of relying on timestamp
        # This ensures uniqueness when multiple commands are created in rapid succession
        cmdid = _enforce_max_jobid_length(f"{util.nearest_second()}_Pick_{userid}_seq{sequence_num}")
    elif correlation_id:
        cmdid = _enforce_max_jobid_length(f"{util.nearest_second()}_Pick_{userid}_{correlation_id}")
    else:
        cmdid = _enforce_max_jobid_length(f"{util.nearest_second()}_Pick_{userid}")
    
    # Handle both "1.9" and "1.9ml" formats
    plate_type_normalized = plate_type if "ml" in plate_type else f"{plate_type}ml"
    biobankid = {"1.9ml": 2, "0.5ml": 1}.get(plate_type_normalized)
    if biobankid is None:
        logger.error(f"Unknown plate type '{plate_type}' specified for pick command. Defaulting to biobank ID 1.")
        biobankid = 1
    
    if parameters is None:
        parameters = []
    
    # Check if user already provided a Source Partition in parameters
    has_source = any(param.get("Parameter") == "Source Partition" for param in parameters)
    
    if not has_source:
        # Use user-specified source_partition if provided, otherwise use defaults
        if source_partition:
            logger.info(f"Using user-specified Source Partition: {source_partition}")
        else:
            # Default source partitions based on biobank host
            if biobankid == 1:  # 0.5ml plates on TTLSWNPR149153
                source_partition = "Storage1"
            elif biobankid == 2:  # 1.9ml plates on TTLSWNPR149071
                source_partition = "Test_21"  # or "Test_22" - confirm with team
            else:
                source_partition = "Storage1"  # Default fallback
            logger.info(f"No Source Partition specified. Using default: {source_partition}")
        
        parameters.append({"Parameter": "Source Partition", "Value": source_partition})

    # Set target interface based on server if not provided
    # Default: Interface11 for server 1, Interface21 for server 2
    if target_interface is None:
        target_interface = "Interface21" if biobankid == 2 else "Interface11"

    cmd = commands.PickCommand(
        userid=userid,
        cmdid=cmdid,
        partition=partition,
        parameters=parameters,
        tubes=tubes,
        biobankid=biobankid,
        plate_type=plate_type_normalized,
        tube_type=plate_type_normalized,
        target_interface=target_interface
    )
    
    # Optional: Wire up inventory callback for explicit plate barcodes.
    # If not set or returns None, position allocator uses Liconic plate separators 
    # like [Plate1], [Plate2] and Liconic auto-selects empty plates.
    cmd.set_inventory_callbacks(uow.inventory.get_empty_plate, None)
    
    uow.biobankqueue.add_job(cmd)
    logger.info(f"Queued pick job {cmd.cmdid} with {len(tubes)} tubes")
    return cmd



#---------------------------------------#
#-----------Event Handlers--------------#
#---------------------------------------#

def handle_import_request(evt: events.ImportRequest, uow: unit_of_work.AbstractUnitOfWork):
    """
    Handle an import request event by converting it into import commands.
    
    Takes an ImportRequest event containing one or more plates and creates separate
    ImportCommand objects for each plate, adding them to the biobank queue. Each command
    is timestamped, attributed to the requesting user, routed to the appropriate partition,
    and mapped to the correct biobank device based on plate type.
    
    Args:
        evt: ImportRequest event containing plates, user ID, purpose, transfer station, and parameters
        uow: Unit of work providing access to the biobank queue
    
    Returns:
        None
    """
    with uow:
        # for list of plates, do separate import commands 
        # loop separates request of multi-plates into own command
        # and each plate has its own plate type
        
        for plate in evt.plates:
            cmd = commands.ImportCommand(f"{util.nearest_second()}_Import_{evt.userid}", evt.userid, evt.purpose_to_partition(plate), evt.transferstation, plate, biobankid = evt.platetype_to_cmd(plate))
            uow.biobankqueue.add_job(cmd)
            #response = uow.enqueue(commands.ImportCommand(f"{util.nearest_second()}_Import_jason.cariaga", 'jason.cariaga', evt.purpose_to_partition(), evt.transferstation, plate)) 
        
    return 

def handle_export_request(evt: events.ImportRequest, uow: unit_of_work.AbstractUnitOfWork):
    """
    Handle an export (retrieve plate) request event by creating and queuing an export command.
    
    Converts an ExportRequest event into an ExportCommand object and adds it to the biobank queue.
    The command is timestamped, attributed to the requesting user, routed to the appropriate
    transfer station, and mapped to the correct biobank device based on plate type.
    
    Args:
        evt: ExportRequest event containing barcode/plate UID, user ID, transfer station, and parameters
        uow: Unit of work providing access to the biobank queue
    
    Returns:
        None
    """
    ic(evt)
    with uow:
        cmd = commands.ExportCommand(f"{util.nearest_second()}_Export_{evt.userid}", evt.userid,  evt.transferstation, evt.parameters, evt.barcode if evt.barcode is not None else evt.pltuid, evt.platetype_to_cmd())
        uow.biobankqueue.add_job(cmd)
        # response = uow.enqueue(commands.ExportCommand(f"{util.nearest_second()}_Export_jason.cariaga", 'jason.cariaga',  evt.transferstation, evt.parameters, evt.barcode if evt.barcode is not None else evt.pltuid, evt.platetype_to_cmd())) 

    return 

def handle_pick_request(evt: events.ImportRequest, uow: unit_of_work.AbstractUnitOfWork):
    """
    Handle a tube pick request event by creating and queuing a pick command.
    
    Converts a PickRequest event into a PickCommand object and adds it to the biobank queue.
    Validates that tubes are present in the request before proceeding. The command is timestamped,
    attributed to the requesting user, routed to the appropriate partition, and mapped to the
    correct biobank device based on plate type.
    
    Args:
        evt: PickRequest event containing tubes, user ID, purpose, parameters, and plate type info
        uow: Unit of work providing access to the biobank queue
    
    Returns:
        None
    """
    with uow:
        # Validate input
        if evt.tubes is None or len(evt.tubes) == 0:
            logger.error("Tubes not found in command. Aborting.")
            return
        
        # Extract source_partition from evt if user provided it
        source_partition = getattr(evt, 'source_partition', None)
        
        # Use helper to create and queue the command
        create_and_queue_pick_command(
            userid=evt.userid,
            tubes=evt.tubes,
            parameters=evt.parameters,
            plate_type=evt.plttype,
            partition=evt.purpose,
            uow=uow,
            source_partition=source_partition  # Pass user-specified source if available
        )
    
    return

# def handle_pick_request(evt: events.ImportRequest, uow: unit_of_work.AbstractUnitOfWork):
#     with uow:
#         if evt.tubes == None:
#             logger.error("Tubes not found in command. Aborting now:")
#             return
#         else:
#             cmd = commands.PickCommand(f"{util.nearest_second()}_Pick_{evt.userid}", evt.userid, evt.purpose_to_partition(plate=None) if not evt.purpose == None else None, evt.parameters, evt.tubes, evt.platetype_to_cmd())
#             uow.biobankqueue.add_job(cmd)
#             # response = uow.enqueue(commands.PickCommand(f"{util.nearest_second()}_Pick_jason.cariaga", 'jason.cariaga', evt.purpose_to_partition(), evt.parameters, evt.tubes, evt.platetype_to_cmd())) 
#     return 

#TODO: Add handle_multi_pick_request(evt: events.MultiPickRequest, uow) - iterate over plates by type (1.9 and 0.5), create PickCommand for each, add to biobankqueue. See handle_pick_request for pattern.

#change to dictionary
#add helpers to domain
# def create_and_queue_pick_command(
#     userid: str,
#     tubes: list,
#     parameters: list,
#     plate_type: str,
#     uow: unit_of_work.AbstractUnitOfWork,
#     partition: str | None = None,
#     correlation_id: str | None = None
# ) -> commands.PickCommand:
#     """
#     Helper function to create and enqueue a PickCommand.
    
#     Args:
#         userid: User ID requesting the pick
#         tubes: List of tube barcodes to pick
#         parameters: Additional parameters for the pick
#         plate_type: Plate type ("1.9" or "0.5")
#         uow: Unit of work for database operations
#         correlation_id: Optional correlation ID for tracking
#     """
#     if correlation_id:
#         cmdid = f"{util.nearest_second()}_Pick_{userid}_{correlation_id}"
#     else:
#         cmdid = f"{util.nearest_second()}_Pick_{userid}"
    
#     platetype_to_cmd = {"1.9": "2", "0.5": "1"}
#     cmd = commands.PickCommand(userid=userid,
#                                cmdid=cmdid,
#                                partition=partition,
#                                parameters=parameters,
#                                tubes=tubes,
#                                biobankid=platetype_to_cmd[plate_type])
#     uow.biobankqueue.add_job(cmd)
#     logger.info(f"Queued pick job {cmd.cmdid} with {len(tubes)} tubes")
#     return cmd

# def get_plate_capacity(plate_type: str) -> int:
#     """Return the vial capacity for a given plate type."""
#     if "1.9" in plate_type:
#         return 48  # 1.9ml plates hold 48 vials
#     elif "0.5" in plate_type:
#         return 96  # 0.5ml plates hold 96 vials
#     else:
#         logger.warning(f"Unknown plate type '{plate_type}', defaulting to 48 capacity")
#         return 48


# def chunk_list(items: list, chunk_size: int) -> list:
#     """Split a list into chunks of specified size."""
#     return [items[i:i + chunk_size] for i in range(0, len(items), chunk_size)]


def handle_multi_pick_request(evt: events.MultiPickRequest, uow: unit_of_work.AbstractUnitOfWork):
    """
    Handle multi-plate pick request.
    Groups tubes by plate type, creates and queues PickCommand(s).
    If tubes exceed plate capacity (48 for 1.9ml, 96 for 0.5ml), multiple commands are created.
    
    NOTE: Liconic already knows tube locations from import - no inventory lookup needed.
    We just pass tube barcodes and let Liconic/PickCommand handle positioning.
    
    For uniqueness: Each pick command gets a sequence number to ensure unique IDs
    even when multiple commands are created in rapid succession.
    """
    ic(evt)
    
    # Validate input
    if evt.tube_groups is None or len(evt.tube_groups) == 0:
        logger.error("No tube groups found in multi-pick request. Aborting.")
        return
    
    with uow:
        # Global sequence counter for this multipick request
        # This ensures each pick command gets a unique ID even if created within the same second
        sequence_counter = 0
        
        # Process each plate type group
        for plate_type, tube_barcodes in evt.tube_groups.items():
            ic(f"Processing plate type: {plate_type}", tube_barcodes)
            
            if not tube_barcodes:
                logger.warning(f"No tubes for plate type {plate_type}. Skipping.")
                continue
            
            # Determine plate capacity and chunk tubes accordingly
            capacity = {"1.9": 48, "0.5": 96}.get(plate_type)
            if capacity is None:
                logger.warning(f"Unknown plate type '{plate_type}' specified. Defaulting to capacity of 48.")
                capacity = 48
            
            # Split tube barcodes into chunks based on plate capacity
            tube_chunks = [tube_barcodes[i:i + capacity] for i in range(0, len(tube_barcodes), capacity)]
            
            logger.info(f"Plate type {plate_type}: {len(tube_barcodes)} tubes split into {len(tube_chunks)} pick command(s) (capacity: {capacity})")
            
            # Process each chunk - each becomes a separate pick command
            for chunk_index, tube_chunk in enumerate(tube_chunks):
                # Translate target partition for the correct server
                # User specifies "Interface1" or "Interface2", we translate to:
                # - Server 1 (0.5ml): Interface11, Interface12
                # - Server 2 (1.9ml): Interface21, Interface22
                server_prefix = "2" if plate_type == "1.9" else "1"
                if evt.target.startswith("Interface") and len(evt.target) <= len("Interface2"):
                    # e.g., "Interface1" -> "Interface11" or "Interface21"
                    interface_num = evt.target[-1]  # Get the "1" from "Interface1"
                    target_partition = f"Interface{server_prefix}{interface_num}"
                else:
                    # Already fully qualified (e.g., "Interface21") or different format
                    target_partition = evt.target
                
                # Build parameters with target interface
                parameters = [
                    {"Parameter": "Target Partition", "Value": target_partition}
                ]
                
                # Use helper to create and queue the command
                # Liconic knows tube locations from import - just pass barcodes
                # Pass sequence_counter for unique ID generation
                create_and_queue_pick_command(
                    userid=evt.userid,
                    tubes=tube_chunk,  # Pass tube barcodes directly (strings)
                    parameters=parameters,
                    plate_type=plate_type,
                    uow=uow,
                    correlation_id=None,
                    source_partition=getattr(evt, 'source_partition', None),
                    target_interface=target_partition,  # Use translated target for empty plate lookup
                    sequence_num=sequence_counter  # Use sequence counter for unique ID
                )
                
                sequence_counter += 1
                logger.info(f"Queued pick command {chunk_index + 1}/{len(tube_chunks)} for {plate_type} with {len(tube_chunk)} tubes (seq: {sequence_counter - 1})")
        
        logger.info(f"Completed multi-pick request for user {evt.userid} with {sequence_counter} total commands")
    
    return

#TODO:make case statement to determine if it needs to be handled
def handle_ready(evt: events.BiobankStatusChange, uow: unit_of_work.AbstractUnitOfWork):
    """
    Handle device ready status by dequeuing and sending the next job if available.
    
    Monitors device ready status changes. When a device (Interface, Storage, or TubePicker)
    becomes ready, checks the job queue for pending commands. If a queued command exists
    and the queue length is acceptable (≤5 jobs), dequeues and forwards the command for
    execution. If the queue is too long, holds the job to prevent system overload.
    
    Args:
        evt: BiobankStatusChange event containing device name, hostname, and ready status
        uow: Unit of work providing access to the biobank queue and command dispatch
    
    Returns:
        None
    """
    with uow:
        # logger.info("handling biobank status change")
        if evt.ready:
            cmd = uow.biobankqueue.check_job()
            
            if not cmd == None: #continues if this is for handling a job in queue rather than websocket status
                if any(substring in evt.device for substring in ["Interface", "Storage", "TubePicker"]) and (isinstance(cmd, commands.ImportCommand) \
                    or isinstance(cmd, commands.ExportCommand) \
                        or  isinstance(cmd, commands.PickCommand) ):
                    logger.info("Sending in a new job")
                    if uow.biobankqueue.get_queue_len() > 5:
                        logger.info("queue is too high at the moment. Must pause on sending jobs until time has passed!!")
                    uow.enqueue(uow.biobankqueue.send_job())
            else:
                logger.info("queue is now empty.")
        else:
            logger.info("device is busy.")
            return

#make case statement to determine if it needs to be handled
def handle_status_change(evt: events.BiobankStatusChange, uow: unit_of_work.AbstractUnitOfWork):
    """
    Publish device status changes to MQTT via Sparkplug B protocol.
    
    Converts BiobankStatusChange events (device state updates) into Sparkplug B DDATA
    messages and publishes them to the configured MQTT broker. Allows remote monitoring
    and state synchronization across the unified namespace.
    
    Args:
        evt: BiobankStatusChange event containing device name, hostname, and status fields
        uow: Unit of work providing access to the SPB listener for MQTT publishing
    
    Returns:
        None
    """
    with uow:
        #logger.info(f"creating spb msg of queue/web socket here: {evt}" )
        uow.spblistener.publish_device_status(evt, device = evt.hostname)
        #uow.spblistener.publish_response(evt.tojson(), device = evt.hostname) #TODO: get device to change based on hostname with web socket


def handle_job_status(evt: events.BiobankJobStatus, uow: unit_of_work.AbstractUnitOfWork):
    """
    Handle job status updates from biobank systems and publish to MQTT.
    
    Retrieves current job status from the biobank API (or uses event listener messages if
    available) and converts the XML response to JSON format. Publishes the job status data
    to MQTT via Sparkplug B protocol for real-time monitoring. Handles both direct API calls
    and event listener messages from external systems.
    
    Args:
        evt: BiobankJobStatus event containing hostname and optional event listener message
        uow: Unit of work providing access to biobank APIs and SPB listener
    
    Returns:
        None
    """
    with uow:
        # logger.info("handling Biobank Web Resource. Parsing jobs now.")
        if evt.eventlistenermsg:
                logger.info(f"recognizing event listener msg from hostname {evt.hostname}. Processing msg now")
                # jsonmsg = evt.eventlistenermsg
                logger.info(evt.eventlistenermsg)
                schedulerxml = evt.eventlistenermsg
                # loadedjson = json.loads(evt.eventlistenermsg)
                # if 'stringValue' in loadedjson['metrics'][0]:
                #     schedulerxml = loadedjson['metrics'][0]['stringValue']
                # uow.spblistener.publish_job_status(hostname = evt.hostname, jsonmsg = jsonmsg, eventlistener = True if evt.eventlistenermsg else False)
                # return
        elif evt.hostname == 1:
            schedulerxml = uow.biobank.get_jobstatuses()
            # jsonmsg = evt.from_xml(schedulerxml)
        elif evt.hostname == 2: #similar code to first if conditionals but for host 2
            schedulerxml = uow.biobank2.get_jobstatuses()
            # jsonmsg = evt.from_xml(schedulerxml)
        else:
            logger.warning("Incorrectly set hostname. This should not happen")
            return
        if schedulerxml is not None and "Error reached:" in schedulerxml:
            logger.warning(f"Connection was reset by the peer on hostname {evt.hostname}.  Will not send any new data until reconnection is made.")
            return
        jsonmsg = evt.from_xml(schedulerxml)
        # logger.info(jsonmsg)
        
        uow.spblistener.publish_job_status(hostname = evt.hostname, jsonmsg = jsonmsg, eventlistener = True if evt.eventlistenermsg else False)

#---------------------------------------#
#-----------Command Handlers--------------#
#---------------------------------------#

#TODO: optimize code
def handle_import_cmd(cmd: commands.ImportCommand, uow: unit_of_work.AbstractUnitOfWork):
    """
    Execute an import command against the biobank and publish results.
    
    Sends a store plate command to the appropriate biobank instance based on plate type,
    publishes queue status updates to MQTT, and enqueues an ImportResponse event with the
    API response. Handles routing between multiple biobank instances (device 1 or 2).
    
    Args:
        cmd: ImportCommand containing plate info, user ID, transfer station, and biobank ID
        uow: Unit of work providing access to biobank APIs, queue, and MQTT publisher
    
    Returns:
        The response object from the biobank API
    """
    with uow:
        #uow.mqttpub.publish_entry("test", "")
        logger.info(cmd)
        if cmd.biobankid == 1:
            response=uow.biobank.importing(cmd)
        elif cmd.biobankid == 2:
            response = uow.biobank2.importing(cmd)
        else:
            logger.error("Invalid plate type specified! Should not happen.")
        queuelen = uow.biobankqueue.get_queue_len()
        ic(queuelen)
        nextjob = uow.biobankqueue.check_job()
        uow.spblistener.publish_queue_data(queuelen, device = cmd.biobankid, jobid = cmd.cmdid, nextjob = nextjob.cmdid if nextjob is not None else "None", platebcr = cmd.plate.barcode)
        
        #logger.info(response.content.decode("utf-8")) #this is what will go to the actual import response, NOT content
        #sending response content into response event
        uow.enqueue(events.ImportResponse(hostname=cmd.biobankid, userid = cmd.userid).fromxml(ic(response), cmd.transferstation)) #using evt to provide request data for context in response
    return response 

def handle_export_cmd(cmd: commands.ExportCommand, uow: unit_of_work.AbstractUnitOfWork):
    """
    Execute an export command against the biobank and publish results.
    
    Sends a retrieve plate command to the appropriate biobank instance based on plate type,
    publishes queue status updates and next job information to MQTT, and enqueues an
    ExportResponse event with the API response. Handles routing between multiple biobank
    instances (device 1 or 2).
    
    Args:
        cmd: ExportCommand containing plate barcode, user ID, transfer station, and biobank ID
        uow: Unit of work providing access to biobank APIs, queue, and MQTT publisher
    
    Returns:
        The response object from the biobank API
    """
    logger.info(cmd)
    with uow:
        if cmd.biobankid == 1:
            response=uow.biobank.exporting(cmd)
        elif cmd.biobankid == 2:
            response = uow.biobank2.exporting(cmd)
        else:
            logger.error("Invalid plate type specified! Should not happen.")
        # response = uow.biobank.exporting(cmd)
        logger.info(response)
        queuelen = uow.biobankqueue.get_queue_len()
        nextjob = uow.biobankqueue.check_job()
        logger.info("queue length is: " + str(queuelen))
        uow.spblistener.publish_queue_data(queuelen, device = cmd.biobankid, jobid = cmd.cmdid, nextjob = nextjob.cmdid if nextjob is not None else "None", platebcr = cmd.barcode)
        
        uow.enqueue(events.ExportResponse(hostname=cmd.biobankid, userid = cmd.userid).fromxml(response, cmd.transferstation))
    return response

def handle_pick_cmd(cmd: commands.PickCommand, uow: unit_of_work.AbstractUnitOfWork):
    """
    Execute a tube pick command against the biobank and publish results.
    
    Sends a pick tubes command to the appropriate biobank instance based on plate type,
    publishes queue status updates and next job information to MQTT, and enqueues a
    PickResponse event with the API response. Handles routing between multiple biobank
    instances (device 1 or 2).
    
    Args:
        cmd: PickCommand containing tube info, user ID, destination partitions, and biobank ID
        uow: Unit of work providing access to biobank APIs, queue, and MQTT publisher
    
    Returns:
        The response object from the biobank API
    """
    with uow:
        if cmd.biobankid == 1:
            response=uow.biobank.picking(cmd)
        elif cmd.biobankid == 2:
            response = uow.biobank2.picking(cmd)
        else:
            logger.error("Invalid plate type specified! Should not happen.")
        # response = uow.biobank.picking(cmd)
        logger.info(response)
        queuelen = uow.biobankqueue.get_queue_len()
        ic(queuelen)
        nextjob = uow.biobankqueue.check_job()
        uow.spblistener.publish_queue_data(queuelen, device = cmd.biobankid, jobid = cmd.cmdid, nextjob = nextjob.cmdid if nextjob is not None else "None", platebcr = cmd.getallbarcodes())
        
        uow.enqueue(events.PickResponse(hostname=cmd.biobankid, userid = cmd.userid).fromxml(response))
    return response


#-----------Response Handlers--------------#

def handle_import_response(evt: events.ImportResponse, uow: unit_of_work.AbstractUnitOfWork):
    """
    Handle the response from an import operation and publish status to MQTT.
    
    Processes the response from a biobank import (store plate) command. If an error
    occurred, enqueues an ErrJobResponse event for error handling and publishing.
    Publishes the response data to MQTT for remote monitoring.
    
    Args:
        evt: ImportResponse event containing job ID, error message, hostname, and response data
        uow: Unit of work providing access to message bus and MQTT publisher
    
    Returns:
        None
    """
    with uow:
        logger.info(f"handling import response here: {evt}" )
                
        if not evt.errormsg == "None":
            #create error event and have handlers publish the error 
            failedjob = events.ErrJobResponse(jobid = evt.jobid, errormsg = evt.errormsg, hostname = evt.hostname, cmdtype = "Import Job")
            uow.enqueue(failedjob)

        uow.spblistener.publish_response(evt.tojson(), device = evt.hostname)
        #if response event has a error, use errormsg to trigger web socket to stay open
        
    return

def handle_export_response(evt: events.ExportResponse, uow: unit_of_work.AbstractUnitOfWork):
    """
    Handle the response from an export operation and publish status to MQTT.
    
    Processes the response from a biobank export (retrieve plate) command. If an error
    occurred, enqueues an ErrJobResponse event for error handling and publishing.
    Publishes the response data to MQTT for remote monitoring.
    
    Args:
        evt: ExportResponse event containing job ID, error message, hostname, and response data
        uow: Unit of work providing access to message bus and MQTT publisher
    
    Returns:
        None
    """
    with uow:
        logger.info(f"handling export response here: {evt}" )
        if not evt.errormsg == "None":
            #create error event and have handlers publish the error 
            failedjob = events.ErrJobResponse(jobid = evt.jobid, errormsg = evt.errormsg, hostname = evt.hostname, cmdtype = "Export Job")
            uow.enqueue(failedjob)
        uow.spblistener.publish_response(evt.tojson(), device = evt.hostname)
        ic(evt.errormsg)
    return

def handle_pick_response(evt: events.PickResponse, uow: unit_of_work.AbstractUnitOfWork):
    """
    Handle the response from a pick operation and publish status to MQTT.
    
    Processes the response from a biobank pick tubes command. If an error occurred,
    enqueues an ErrJobResponse event for error handling and publishing. Publishes the
    response data to MQTT for remote monitoring.
    
    Args:
        evt: PickResponse event containing job ID, error message, hostname, and response data
        uow: Unit of work providing access to message bus and MQTT publisher
    
    Returns:
        None
    """
    with uow:
        logger.info(f"handling export response here: {evt}" )
        if not evt.errormsg == "None":
            #create error event and have handlers publish the error 
            failedjob = events.ErrJobResponse(jobid = evt.jobid, errormsg = evt.errormsg, hostname = evt.hostname, cmdtype = "Pick Job")
            uow.enqueue(failedjob)
        uow.spblistener.publish_response(evt.tojson(), device = evt.hostname)
        ic(evt.errormsg)
    return

def handle_error_job(evt: events.ErrJobResponse, uow: unit_of_work.AbstractUnitOfWork):
    """
    Publish error job responses to MQTT for remote error monitoring.
    
    Takes error job events that have occurred during command execution and publishes
    them to the appropriate device via Sparkplug B MQTT messages for real-time alerting
    and error tracking.
    
    Args:
        evt: ErrJobResponse event containing job ID, error message, hostname, and command type
        uow: Unit of work providing access to the SPB listener for MQTT publishing
    
    Returns:
        None
    """
    with uow: 
        logger.info(f"Handling error response for job {evt.jobid} here: ")
        uow.spblistener.publish_latest_error(evt.tojson(), hostname = evt.hostname)
        
    return

EVENT_HANDLERS = {
    events.ImportRequest: [handle_import_request],
    events.ExportRequest: [handle_export_request],
    events.PickRequest: [handle_pick_request],
    events.MultiPickRequest: [handle_multi_pick_request],
    events.ImportResponse: [handle_import_response],
    events.ExportResponse: [handle_export_response],
    events.PickResponse: [handle_pick_response],
    events.BiobankStatusChange: [handle_ready, handle_status_change], #status change publishes statuses to mqtt, ready checks if device is ready and enqueues next up in queue if so
    events.BiobankJobStatus: [handle_job_status],
    #events.CurrentJob: [handle_currentjob],
    events.ErrJobResponse: [handle_error_job]
    #events.FinishedJob: [handle_dispatch_nextjob], #for different finished jobs make multiple functions
    #events.FinishedJob: [handle_hold_nextjob],
}
COMMAND_HANDLERS = {
    #commands.StoreResponse: handle_store_response,
    commands.ImportCommand: handle_import_cmd,
    commands.ExportCommand: handle_export_cmd,
    commands.PickCommand: handle_pick_cmd,
}
