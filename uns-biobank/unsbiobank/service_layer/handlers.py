from loguru import logger
from dataclasses import asdict
from unsbiobank.service_layer import unit_of_work
from unsbiobank.domain import commands, events, model
from unsbiobank.adapters import biobankapi
import sys
#import requests

#-----------Event Handlers--------------#
def handle_import_request(evt: events.ImportRequest, uow: unit_of_work.AbstractUnitOfWork):
    
    with uow:
        #does nothing, need to figure out what to do to map more complicated inputs in future
        evt.to_command()
        #TODO: figure out what to do with current import event before sending data to import command
        uow.enqueue(commands.ImportCommand('StorePlate', 'ADMIN', evt.purpose_to_partition(), evt.plates))
    return

def handle_export_request(evt: events.ImportRequest, uow: unit_of_work.AbstractUnitOfWork):
    return

def handle_pick_request(evt: events.ImportRequest, uow: unit_of_work.AbstractUnitOfWork):
    return


#-----------Command Handlers--------------#
def handle_store_response(cmd: commands.StoreResponse, uow: unit_of_work.AbstractUnitOfWork):
    return

def handle_import_cmd(cmd: commands.ImportCommand, uow: unit_of_work.AbstractUnitOfWork):

    with uow:
        uow.mqttpub.publish_entry("test", "")
        logger.info(cmd)
        response=uow.biobank.importing(cmd)
        
        #xml_data = cmd.toxml()
        #need to process request data to xml from a post request from this application
        # url = f'TTLSWNPR149153:8080/Scheduler/webresources/xml/{cmd.cmdid}' 
        # headers = {'Content-type': 'application/xml; charset=UTF-8'}
        # response = requests.post(url, data=xml_data, headers=headers)
        
    return response

def handle_export_cmd(cmd: commands.ExportCommand, uow: unit_of_work.AbstractUnitOfWork):
    return

def handle_pick_cmd(cmd: commands.PickCommand, uow: unit_of_work.AbstractUnitOfWork):
    return


EVENT_HANDLERS = {
    events.ImportRequest: [handle_import_request],
    events.ExportRequest: [handle_export_request],
    events.PickRequest: [handle_pick_request],
    #events.CurrentJob: [handle_currentjob],
    #events.FinishedJob: [handle_finishedjob],
}
COMMAND_HANDLERS = {
    commands.StoreResponse: handle_store_response,
    commands.ImportCommand: handle_import_cmd,
    commands.ExportCommand: handle_export_cmd,
    commands.PickCommand: handle_pick_cmd,
    #commands.ArchiveErrorFile: handle_archive_error,
}
