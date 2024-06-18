import inspect
from unsbiobank.service_layer import handlers, unit_of_work, messagebus
from unsbiobank.domain import model, events
from icecream import ic
from loguru import logger
import sys
from unsbiobank.entrypoints.mqtt_eventconsumer import HiveMQSubscribe
from unsbiobank.adapters import mqtt_eventpublisher, biobankapi
from threading import Thread
import asyncio

def bootstrap(
    start_orm: bool = True,
    uow: unit_of_work.AbstractUnitOfWork = unit_of_work.MQTTUnitOfWork(),
    #conf=config.create_config("config.json"),
    import_lims = None, 
    event_handlers=handlers.EVENT_HANDLERS,
    command_handlers=handlers.COMMAND_HANDLERS,
    ispytest=False, #if dev pushes test requests
    isinitschema: bool = False #used for running on adminschema
) -> messagebus.MessageBus:
    
    # if not ispytest:
    #     with uow:
    #         uow.mqttpub.clear_entry("test")
            
    dependencies = {"uow": uow}

    injected_event_handlers = {
        event_type: [
            inject_dependencies(handler, dependencies) for handler in handlers]
        for event_type, handlers in event_handlers.items()
    }
    injected_command_handlers = {
        command_type: inject_dependencies(handler, dependencies)
        for command_type, handler in command_handlers.items()
    }

    #making bus an actor reference
    bus = messagebus.MessageBus.start(
        uow=uow,
        event_handlers=injected_event_handlers,
        command_handlers=injected_command_handlers,
    )

    if not ispytest:
        #making client another actor reference for flask/bootstrap
        clientsub = HiveMQSubscribe("tarpmpdapp03d", 1883, development=True, bus=bus) #topic subscribed to changes to ".../prod is development is False"
        uow.spblistener = clientsub
        biobankwebsocket1 = biobankapi.BiobankWebSocket_1(uow = uow)        
        # ws1thread = Thread(target = uow.biobankwebsocket1.start_ws())
        # ws1thread.start()
        
        # uow.biobankwebsocket1 = biobankapi.BiobankWebSocket_1(uow = uow)
        coroutines = asyncio.gather(biobankwebsocket1.start_ws())
        
    logger.info("starting bus")
    return bus, coroutines

def inject_dependencies(handler, dependencies):
    params = inspect.signature(handler).parameters
    deps = {
        name: dependency for name, dependency in dependencies.items() if name in params
    }

    def injected_handler(message):
        return handler(message, **deps)

    injected_handler.__name__ = handler.__name__ + "_injected"
    return injected_handler
