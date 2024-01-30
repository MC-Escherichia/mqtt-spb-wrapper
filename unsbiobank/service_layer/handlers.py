from loguru import logger
from dataclasses import asdict
from unsbiobank.service_layer import unit_of_work
from unsbiobank.domain import commands, events, model
import sys

# def handle_currentjob():
#   pass

# def handle_finishedjob():

EVENT_HANDLERS = {
    #events.CurrentJob: [handle_currentjob],
    #events.FinishedJob: [handle_finishedjob],
}
COMMAND_HANDLERS = {
    
    #commands.ArchiveErrorFile: handle_archive_error,
}
