from loguru import logger
from dataclasses import asdict
from unsbiobank.service_layer import unit_of_work
from unsbiobank.domain import commands, events, model
from unsbiobank.adapters import biobankapi
import sys

#-----------Event Handlers--------------#
def handle_import_request(evt: events.ImportRequest, uow: unit_of_work.AbstractUnitOfWork):
    return

def handle_export_request(evt: events.ImportRequest, uow: unit_of_work.AbstractUnitOfWork):
    return

def handle_pick_request(evt: events.ImportRequest, uow: unit_of_work.AbstractUnitOfWork):
    return


#-----------Command Handlers--------------#
def handle_store_result(cmd: commands.StoreResult, uow: unit_of_work.AbstractUnitOfWork):
    return

def handle_import_cmd(cmd: commands.ImportCommand, uow: unit_of_work.AbstractUnitOfWork):
    
    result = biobankapi.ToBioBankAPI(cmd.command)
    with uow:
        logger.info(str(result.get_xml_data()))
        
    return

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
    commands.StoreResult: handle_store_result,
    commands.ImportCommand: handle_import_cmd,
    commands.ExportCommand: handle_export_cmd,
    commands.PickCommand: handle_pick_cmd,
    #commands.ArchiveErrorFile: handle_archive_error,
}
