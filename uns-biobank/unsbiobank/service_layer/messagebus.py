from __future__ import annotations
from loguru import logger
from collections import deque
from icecream import ic 
import itertools as itertools
from typing import Callable, Dict, List, Union, Type, TYPE_CHECKING
from unsbiobank.domain import commands, events, model
from unsbiobank.service_layer import unit_of_work
import pykka
import threading

Message = Union[commands.Command, events.Event, model.BioBankQueue]

class MessageBus(pykka.ThreadingActor):
    def __init__(
        self,
        uow: unit_of_work.AbstractUnitOfWork,
        event_handlers: Dict[Type[events.Event], List[Callable]],
        command_handlers: Dict[Type[commands.Command], Callable],
        ispytest=False
    ):
        super().__init__()
        self.queue = deque([])
        self.uow = uow
        self.event_handlers = event_handlers
        self.command_handlers = command_handlers
        logger.info(f"initializing bus at: {threading.current_thread()}")

    #make on_receive for bus.tell calls in pykka
    #figure out processing queue for threads
    def on_receive(self, message):
        if isinstance(message, Message.__args__):
            #logger.info("message is a command | event | queue model")
            return self.handle(message)
        elif message == 'uow':
            return self.uow 
        else:
            return self.handle(message)
    
    #make _handle if using bus.tell over bus.handle
    def handle(self, message: Message): #handling any message puts on main thread
        self.queue.append(message)
        self.results = []
        # logger.info(f"handling message in bus at: {threading.current_thread()}")
        while len(self.queue) > 0:
            message = self.queue.popleft() 
            if isinstance(message, events.Event):
                self.handle_event(message)
            elif isinstance(message, commands.Command):
                self.results.append(self.handle_command(message))
            elif isinstance(message, model.JobQueue): #if response hasnt been sent yet from liconic, push any commands to model.Jobqueue?
                self.queue.extend(message.get_job())
            else:
                raise Exception(f"{message} was not an Event or Command")
        return self.results

    def handle_event(self, event: events.Event):
        for handler in self.event_handlers[type(event)]:
            try:
                #TODO: set event parser for non job status/heartbeat related handlers
                # if not isinstance(event, events.BiobankJobStatus) or not isinstance(event, events.BiobankJobStatus):
                #     logger.debug(f"handling event {event} with handler {handler.__name__}")
                handler(event)
                self.queue.extend(self.uow.collect_new_events())
            except Exception:
                logger.exception(f"Exception handling event {event}")
                continue

    def handle_command(self, command: commands.Command):
        # with self.uow as uow:
        #     uow.raman_db.sync(command)
        #     logger.debug(f"handling command {command}")
        try:
            handler = self.command_handlers[type(command)]
            handler(command)
            self.queue.extend(self.uow.collect_new_events())
        except Exception:
            logger.exception(f"Exception handling command {command}")
            raise
