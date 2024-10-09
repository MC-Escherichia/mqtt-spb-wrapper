from loguru import logger
from dataclasses import asdict
from unsbiobank.service_layer import unit_of_work
from unsbiobank.domain import commands, events, model, util
import sys
from icecream import ic


#---------------------------------------#
#-----------Event Handlers--------------#
#---------------------------------------#

def handle_import_request(evt: events.ImportRequest, uow: unit_of_work.AbstractUnitOfWork):
    
    with uow:
        # for list of plates, do separate import commands 
        # loop separates request of multi-plates into own command
        # and each plate has its own plate type
        
        for plate in evt.plates:
            cmd = commands.ImportCommand(f"{util.nearest_second()}_Import_jason.cariaga", evt.userid, evt.purpose_to_partition(), evt.transferstation, plate, biobankid = evt.platetype_to_cmd(plate))
            uow.biobankqueue.add_job(cmd)
            #response = uow.enqueue(commands.ImportCommand(f"{util.nearest_second()}_Import_jason.cariaga", 'jason.cariaga', evt.purpose_to_partition(), evt.transferstation, plate)) 
        
    return 

def handle_export_request(evt: events.ImportRequest, uow: unit_of_work.AbstractUnitOfWork):
    ic(evt)
    with uow:
        cmd = commands.ExportCommand(f"{util.nearest_second()}_Export_jason.cariaga", evt.userid,  evt.transferstation, evt.parameters, evt.barcode if evt.barcode is not None else evt.pltuid, evt.platetype_to_cmd())
        uow.biobankqueue.add_job(cmd)
        # response = uow.enqueue(commands.ExportCommand(f"{util.nearest_second()}_Export_jason.cariaga", 'jason.cariaga',  evt.transferstation, evt.parameters, evt.barcode if evt.barcode is not None else evt.pltuid, evt.platetype_to_cmd())) 

    return 

def handle_pick_request(evt: events.ImportRequest, uow: unit_of_work.AbstractUnitOfWork):
    with uow:
        if evt.tubes == None:
            logger.error("Tubes not found in command. Aborting now:")
            return
        else:
            cmd = commands.PickCommand(f"{util.nearest_second()}_Pick_jason.cariaga", evt.userid, evt.purpose_to_partition(), evt.parameters, evt.tubes, evt.platetype_to_cmd())
            uow.biobankqueue.add_job(cmd)
            # response = uow.enqueue(commands.PickCommand(f"{util.nearest_second()}_Pick_jason.cariaga", 'jason.cariaga', evt.purpose_to_partition(), evt.parameters, evt.tubes, evt.platetype_to_cmd())) 
    return 


#TODO:make case statement to determine if it needs to be handled
def handle_ready(evt: events.BiobankStatusChange, uow: unit_of_work.AbstractUnitOfWork):
    with uow:
        logger.info("handling biobank status change")
        if evt.ready:
            cmd = uow.biobankqueue.check_job()
            
            if not cmd == None: #continues if this is for handling a job in queue rather than websocket status
                if (evt.device == "Interface11" and isinstance(cmd, commands.ImportCommand)) \
                    or (evt.device == "Storage11" and isinstance(cmd, commands.ExportCommand)) \
                        or (evt.device == "TubePicker11" and isinstance(cmd, commands.PickCommand)):
    
                    uow.enqueue(uow.biobankqueue.send_job())
        else:
            return

#make case statement to determine if it needs to be handled
def handle_status_change(evt: events.BiobankStatusChange, uow: unit_of_work.AbstractUnitOfWork):
    
    with uow:
        logger.info(f"creating spb msg of queue/web socket here: {evt}" )
        uow.spblistener.publish_status(evt, device = evt.hostname)
        #uow.spblistener.publish_response(evt.tojson(), device = evt.hostname) #TODO: get device to change based on hostname with web socket


#---------------------------------------#
#-----------Command Handlers--------------#
#---------------------------------------#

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
        uow.spblistener.publish_queue_data(queuelen, device = cmd.biobankid, jobid = cmd.cmdid)
        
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
        ic(queuelen)
        uow.spblistener.publish_queue_data(queuelen, device = cmd.biobankid, jobid = cmd.cmdid)
        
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
        uow.spblistener.publish_queue_data(queuelen, device = cmd.biobankid, jobid = cmd.cmdid)
        
        uow.enqueue(events.PickResponse(hostname=cmd.biobankid, userid = cmd.userid).fromxml(response))
    return response


#-----------Response Handlers--------------#

def handle_import_response(evt: events.ImportResponse, uow: unit_of_work.AbstractUnitOfWork):
    with uow:
        logger.info(f"handling import response here: {evt}" )
        uow.spblistener.publish_response(evt.tojson(), device = evt.hostname)
        #if response event has a error, use errormsg to trigger web socket to stay open
        
    return

def handle_export_response(evt: events.ExportResponse, uow: unit_of_work.AbstractUnitOfWork):
    with uow:
        logger.info(f"handling export response here: {evt}" )
        uow.spblistener.publish_response(evt.tojson(), device = evt.hostname)
        ic(evt.errormsg)
    return

def handle_pick_response(evt: events.PickResponse, uow: unit_of_work.AbstractUnitOfWork):
    with uow:
        logger.info(f"handling export response here: {evt}" )
        uow.spblistener.publish_response(evt.tojson(), device = evt.hostname)
        ic(evt.errormsg)
    return



EVENT_HANDLERS = {
    events.ImportRequest: [handle_import_request],
    events.ExportRequest: [handle_export_request],
    events.PickRequest: [handle_pick_request],
    events.ImportResponse: [handle_import_response],
    events.ExportResponse: [handle_export_response],
    events.PickResponse: [handle_pick_response],
    events.BiobankStatusChange: [handle_ready, handle_status_change] #status change publishes statuses to mqtt, ready checks if device is ready and enqueues next up in queue if so
    #events.CurrentJob: [handle_currentjob],
    #events.ErrJobResponse: [handle_error_job]
    #events.FinishedJob: [handle_dispatch_nextjob], #for different finished jobs make multiple functions
    #events.FinishedJob: [handle_hold_nextjob],
}
COMMAND_HANDLERS = {
    #commands.StoreResponse: handle_store_response,
    commands.ImportCommand: handle_import_cmd,
    commands.ExportCommand: handle_export_cmd,
    commands.PickCommand: handle_pick_cmd,
}
