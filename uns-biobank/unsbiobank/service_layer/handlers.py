from loguru import logger
from dataclasses import asdict
from unsbiobank.service_layer import unit_of_work
from unsbiobank.domain import commands, events, model, util
import sys
from icecream import ic
from unsbiobank.adapters.inventory import LiconicInventoryAdapter


#---------------------------------------#
#-----------Helper Functions------------#
#---------------------------------------#

def create_and_queue_pick_command(
    userid: str,
    tubes: list,
    parameters: list,
    plate_type: str,
    uow: unit_of_work.AbstractUnitOfWork,
    partition: str = None,
    correlation_id: str = None,
    source_partition: str = None,
    target_interface: str = None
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
    
    Returns:
        The created PickCommand
    """
    if correlation_id:
        cmdid = f"{util.nearest_second()}_Pick_{userid}_{correlation_id}"
    else:
        cmdid = f"{util.nearest_second()}_Pick_{userid}"
    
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
    
    with uow:
        # for list of plates, do separate import commands 
        # loop separates request of multi-plates into own command
        # and each plate has its own plate type
        
        for plate in evt.plates:
            # Include plate barcode in cmdid to ensure uniqueness when importing multiple plates
            cmd = commands.ImportCommand(f"{util.nearest_second()}_Import_{plate.barcode}_{evt.userid}", evt.userid, evt.purpose_to_partition(plate), evt.transferstation, plate, biobankid = evt.platetype_to_cmd(plate))
            uow.biobankqueue.add_job(cmd)
            #response = uow.enqueue(commands.ImportCommand(f"{util.nearest_second()}_Import_jason.cariaga", 'jason.cariaga', evt.purpose_to_partition(), evt.transferstation, plate)) 
        
    return 

def handle_export_request(evt: events.ImportRequest, uow: unit_of_work.AbstractUnitOfWork):
    ic(evt)
    with uow:
        cmd = commands.ExportCommand(f"{util.nearest_second()}_Export_{evt.userid}", evt.userid,  evt.transferstation, evt.parameters, evt.barcode if evt.barcode is not None else evt.pltuid, evt.platetype_to_cmd())
        uow.biobankqueue.add_job(cmd)
        # response = uow.enqueue(commands.ExportCommand(f"{util.nearest_second()}_Export_jason.cariaga", 'jason.cariaga',  evt.transferstation, evt.parameters, evt.barcode if evt.barcode is not None else evt.pltuid, evt.platetype_to_cmd())) 

    return 

def handle_pick_request(evt: events.PickRequest, uow: unit_of_work.AbstractUnitOfWork):
    """Handle single plate pick request."""
    ic(evt)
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
    """
    ic(evt)
    
    # Validate input
    if evt.tube_groups is None or len(evt.tube_groups) == 0:
        logger.error("No tube groups found in multi-pick request. Aborting.")
        return
    
    with uow:
        # Generate a correlation ID for this multi-pick request
        correlation_id = f"{util.nearest_second()}_MultiPick_{evt.userid}"
        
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
                create_and_queue_pick_command(
                    userid=evt.userid,
                    tubes=tube_chunk,  # Pass tube barcodes directly (strings)
                    parameters=parameters,
                    plate_type=plate_type,
                    uow=uow,
                    correlation_id=f"{correlation_id}_{plate_type}_chunk{chunk_index + 1}",
                    source_partition=getattr(evt, 'source_partition', None),
                    target_interface=target_partition  # Use translated target for empty plate lookup
                )
                
                logger.info(f"Queued pick command {chunk_index + 1}/{len(tube_chunks)} for {plate_type} with {len(tube_chunk)} tubes")
        
        logger.info(f"Completed multi-pick request {correlation_id}")
    
    return

#TODO:make case statement to determine if it needs to be handled
def handle_ready(evt: events.BiobankStatusChange, uow: unit_of_work.AbstractUnitOfWork):
    """
    determine if the device is ready to receive a new command, and if so, check if 
    there is a job in the queue that can be sent for that device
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
                    uow.enqueue(uow.biobankqueue.send_job())
        else:
            return

#make case statement to determine if it needs to be handled
def handle_status_change(evt: events.BiobankStatusChange, uow: unit_of_work.AbstractUnitOfWork):
    """
    publishes status change to MQTT server
    """
    with uow:
        # logger.info(f"creating spb msg of queue/web socket here: {evt}" )
        uow.spblistener.publish_device_status(evt, device = evt.hostname)
        #uow.spblistener.publish_response(evt.tojson(), device = evt.hostname) #TODO: get device to change based on hostname with web socket


def handle_job_status(evt: events.BiobankJobStatus, uow: unit_of_work.AbstractUnitOfWork):
    with uow:
        # logger.info("handling Biobank Web Resource. Parsing jobs now.")
        if evt.hostname == 1:
            jobstatuses = uow.biobank.get_jobstatuses()
        elif evt.hostname == 2:
            jobstatuses = uow.biobank2.get_jobstatuses()
        else:
            logger.warning("Incorrectly set hostname. This should not happen")
            return
        if "Error reached:" in jobstatuses:
            logger.warning(f"Connection was reset by the peer on hostname {evt.hostname}.  Will not send any new data until reconnection is made.")
            return
        jsonmsg = evt.from_xml(jobstatuses)
        # logger.info(jsonmsg)
        
        uow.spblistener.publish_job_status(hostname = evt.hostname, jsonmsg = jsonmsg)

#---------------------------------------#
#-----------Command Handlers--------------#
#---------------------------------------#

#TODO: optimize code
def handle_import_cmd(cmd: commands.ImportCommand, uow: unit_of_work.AbstractUnitOfWork):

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
    with uow:
        logger.info(f"handling export response here: {evt}" )
        if not evt.errormsg == "None":
            #create error event and have handlers publish the error 
            failedjob = events.ErrJobResponse(jobid = evt.jobid, errormsg = evt.errormsg, hostname = evt.hostname, cmdtype = "Import Job")
            uow.enqueue(failedjob)
        uow.spblistener.publish_response(evt.tojson(), device = evt.hostname)
        ic(evt.errormsg)
    return

def handle_pick_response(evt: events.PickResponse, uow: unit_of_work.AbstractUnitOfWork):
    with uow:
        logger.info(f"handling export response here: {evt}" )
        if not evt.errormsg == "None":
            #create error event and have handlers publish the error 
            failedjob = events.ErrJobResponse(jobid = evt.jobid, errormsg = evt.errormsg, hostname = evt.hostname, cmdtype = "Import Job")
            uow.enqueue(failedjob)
        uow.spblistener.publish_response(evt.tojson(), device = evt.hostname)
        ic(evt.errormsg)
    return

def handle_error_job(evt: events.ErrJobResponse, uow: unit_of_work.AbstractUnitOfWork):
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
