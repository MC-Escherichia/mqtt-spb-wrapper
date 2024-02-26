import inspect
from unsbiobank.service_layer import handlers, unit_of_work, messagebus
from unsbiobank.domain import model, events
from icecream import ic
from loguru import logger
import sys
from unsbiobank.entrypoints.mqtt_eventconsumer import HiveMQSubscribe
from unsbiobank.adapters import mqtt_eventpublisher
import threading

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
    
    with uow:
        #uow.publish_entry("biobank/dev/test", 'Hello World')
        if not ispytest:
            uow.mqttpub.clear_entry("test")
            #uow.mqttpub.publish_test_import()
            
    dependencies = {"uow": uow}

    injected_event_handlers = {
        event_type: [
            inject_dependencies(handler, dependencies) for handler in handlers]
        for event_type, handlers in handlers.EVENT_HANDLERS.items()
    }
    injected_command_handlers = {
        command_type: inject_dependencies(handler, dependencies)
        for command_type, handler in handlers.COMMAND_HANDLERS.items()
    }

    #making bus an actor reference
    bus = messagebus.MessageBus.start(
        uow=uow,
        event_handlers=injected_event_handlers,
        command_handlers=injected_command_handlers,
    )

    #making client another actor reference for flask/bootstrap
    clientsub = HiveMQSubscribe.start("tarpmpdapp03d", 1883, development=True, bus=bus) #topic subscribed to changes to ".../prod is development is False"
    # clientsub.start()
    
    logger.info("starting bus")
    return bus

def inject_dependencies(handler, dependencies):
    params = inspect.signature(handler).parameters
    deps = {
        name: dependency for name, dependency in dependencies.items() if name in params
    }

    def injected_handler(message):
        return handler(message, **deps)

    injected_handler.__name__ = handler.__name__ + "_injected"
    return injected_handler
