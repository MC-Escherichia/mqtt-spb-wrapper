import inspect
from unsbiobank.service_layer import handlers, unit_of_work, messagebus, config
from unsbiobank.domain import model, events
from icecream import ic
from loguru import logger
import sys
from unsbiobank.entrypoints.mqtt_eventconsumer import HiveMQSubscribe
from unsbiobank.adapters import mqtt_eventpublisher, biobankapi
from threading import Thread
import os

#-------------------------------------------------------------
# Instantiates the message bus, unit of work, and event/command handlers 
# for the application.
#-------------------------------------------------------------

def bootstrap(
    start_orm: bool = True,
    uow: unit_of_work.AbstractUnitOfWork = unit_of_work.MQTTUnitOfWork(),
    conf=config.create_config("config.json"),
    import_lims = None, 
    event_handlers=handlers.EVENT_HANDLERS,
    command_handlers=handlers.COMMAND_HANDLERS,
    ispytest=False, #if dev pushes test requests
    isinitschema: bool = False #used for running on adminschema
) -> messagebus.MessageBus:
    
    if os.path.exists('unsbiobank/entrypoints/static/log.txt'):
        os.remove('unsbiobank/entrypoints/static/log.txt')
    log_format = "<green>{time:YYYY-MM-DD HH:mm:ss.SSS zz}</green> | <level>{level: <8}</level> | <yellow>Line {line: >4} ({file}):</yellow> <b>{message}</b>"
    logger.add('unsbiobank/entrypoints/static/log.txt', format=log_format)
    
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
        clientsub = HiveMQSubscribe(conf["mqtt_redis"]["hostname"], 1883, development=True, bus=bus) #topic subscribed to changes to ".../prod is development is False"
        uow.spblistener = clientsub
        uow.biobankwebsocket1 = biobankapi.BiobankWebSocket_1.start(uow = uow, bus = bus).proxy() 
        ws1_result = uow.biobankwebsocket1.start_ws() 
        logger.info("Starting web socket of 1st Liconic server.")
        uow.biobankwebsocket2 = biobankapi.BiobankWebSocket_2.start(uow = uow, bus = bus).proxy() 
        ws2_result = uow.biobankwebsocket2.start_ws() 
        logger.info("Starting web socket of 1st Liconic server.")
        # uow.biobankwebsocket1 = biobankapi.BiobankWebSocket_1(uow = uow)
        #coroutines = biobankwebsocket1.start_ws()
        #coroutines = [asyncio.to_thread(biobankwebsocket1.start_ws())]
        
    logger.info("starting bus")
    return bus#, coroutines

def inject_dependencies(handler, dependencies):
    params = inspect.signature(handler).parameters
    deps = {
        name: dependency for name, dependency in dependencies.items() if name in params
    }

    def injected_handler(message):
        return handler(message, **deps)

    injected_handler.__name__ = handler.__name__ + "_injected"
    return injected_handler
