from loguru import logger
from dataclasses import asdict
# from biobank.adapters import unit_of_work
# from biobank.domain import commands, events, model
import sys
logger.info(sys.path)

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
