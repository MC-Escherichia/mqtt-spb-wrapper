from loguru import logger
from dataclasses import asdict
from unsbiobank.service_layer import unit_of_work
from unsbiobank.domain import commands, events, model, util
import sys
from icecream import ic
import json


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
            cmd = commands.ImportCommand(f"{util.nearest_second()}_Import_{evt.userid}", evt.userid, evt.purpose_to_partition(plate), evt.transferstation, plate, biobankid = evt.platetype_to_cmd(plate), parameters=evt.parameters)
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
        if evt.tubes == None:
            logger.error("Tubes not found in command. Aborting now:")
            return
        else:
            cmd = commands.PickCommand(f"{util.nearest_second()}_Pick_{evt.userid}", evt.userid, evt.purpose_to_partition(plate=None) if not evt.purpose == None else None, evt.parameters, evt.tubes, evt.platetype_to_cmd())
            uow.biobankqueue.add_job(cmd)
            # response = uow.enqueue(commands.PickCommand(f"{util.nearest_second()}_Pick_jason.cariaga", 'jason.cariaga', evt.purpose_to_partition(), evt.parameters, evt.tubes, evt.platetype_to_cmd())) 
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
        logger.info("handling biobank status change")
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
        uow.spblistener.publish_queue_data(queuelen, device = cmd.biobankid, jobid = cmd.cmdid, nextjob = uow.biobankqueue.check_job(), platebcr = cmd.plate.barcode)
        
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
        uow.spblistener.publish_queue_data(queuelen, device = cmd.biobankid, jobid = cmd.cmdid, nextjob = nextjob.cmdid if not nextjob == None else "None", platebcr = cmd.barcode)
        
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
        uow.spblistener.publish_queue_data(queuelen, device = cmd.biobankid, jobid = cmd.cmdid, nextjob = uow.biobankqueue.check_job(), platebcr = cmd.getallbarcodes())
        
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
            failedjob = events.ErrJobResponse(jobid = evt.jobid, errormsg = evt.errormsg, hostname = evt.hostname, cmdtype = "Import Job")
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
            failedjob = events.ErrJobResponse(jobid = evt.jobid, errormsg = evt.errormsg, hostname = evt.hostname, cmdtype = "Import Job")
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
