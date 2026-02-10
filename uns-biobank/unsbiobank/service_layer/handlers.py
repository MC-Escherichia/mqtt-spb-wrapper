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
    ic(evt)
    with uow:
        cmd = commands.ExportCommand(f"{util.nearest_second()}_Export_{evt.userid}", evt.userid,  evt.transferstation, evt.parameters, evt.barcode if evt.barcode is not None else evt.pltuid, evt.platetype_to_cmd())
        uow.biobankqueue.add_job(cmd)
        # response = uow.enqueue(commands.ExportCommand(f"{util.nearest_second()}_Export_jason.cariaga", 'jason.cariaga',  evt.transferstation, evt.parameters, evt.barcode if evt.barcode is not None else evt.pltuid, evt.platetype_to_cmd())) 

    return 

def handle_pick_request(evt: events.ImportRequest, uow: unit_of_work.AbstractUnitOfWork):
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
    determine if the device is ready to receive a new command, and if so, check if 
    there is a job in the queue that can be sent for that device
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
                logger.info("queue is empty.")
        else:
            logger.info("device not ready yet.")
            return

#make case statement to determine if it needs to be handled
def handle_status_change(evt: events.BiobankStatusChange, uow: unit_of_work.AbstractUnitOfWork):
    """
    publishes status change to MQTT server
    """
    with uow:
        logger.info(f"creating spb msg of queue/web socket here: {evt}" )
        uow.spblistener.publish_device_status(evt, device = evt.hostname)
        #uow.spblistener.publish_response(evt.tojson(), device = evt.hostname) #TODO: get device to change based on hostname with web socket


def handle_job_status(evt: events.BiobankJobStatus, uow: unit_of_work.AbstractUnitOfWork):
    with uow:
        # logger.info("handling Biobank Web Resource. Parsing jobs now.")
        if evt.hostname == 1:
            if evt.eventlistenermsg:
                logger.info("recognizing event listener msg from hostname 1. Processing msg now")
                # jsonmsg = evt.eventlistenermsg
                jsonload = json.loads(evt.eventlistenermsg)
                if 'stringValue' in jsonload['metrics'][0]:
                    schedulerxml = jsonload['metrics'][0]['stringValue']
            else:
                schedulerxml = uow.biobank.get_jobstatuses()
                # jsonmsg = evt.from_xml(schedulerxml)
        elif evt.hostname == 2:
            if evt.eventlistenermsg:
                logger.info("recognizing event listener msg from hostname 2. Processing msg now")
                # jsonmsg = evt.eventlistenermsg
                jsonload = json.loads(evt.eventlistenermsg)
                if 'stringValue' in jsonload['metrics'][0]:
                    schedulerxml = jsonload['metrics'][0]['stringValue']
                else:
                    logger.error('The POST request did not receive the proper string value metric needed!  This should not happen.')
                    return
            else:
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
