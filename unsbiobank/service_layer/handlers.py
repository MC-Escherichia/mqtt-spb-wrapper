from loguru import logger
from dataclasses import asdict
from unsbiobank.adapters import unit_of_work
from unsbiobank.domain import commands, events, model
import sys
logger.info(sys.path)

#-----------Event Handlers--------------#
def handle_import_request(evt: events.ImportRequest):
    return

def handle_export_request():
    return

def handle_pick_request():
    return


#-----------Command Handlers--------------#
def handle_store_result(cmd: commands.StoreResult):
    return

def handle_import_cmd(cmd: commands.ImportCommand):
    return

def handle_export_cmd():
    return

def handle_pick_cmd():
    return


EVENT_HANDLERS = {
    events.ImportRequest: handle_import_request,
    events.ExportRequestRequest: handle_export_request,
    events.PickRequest: handle_pick_request,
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
