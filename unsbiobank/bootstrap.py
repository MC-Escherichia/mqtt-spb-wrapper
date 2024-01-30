import inspect
from unsbiobank.service_layer import handlers, unit_of_work, messagebus
from unsbiobank.domain import model, events
from icecream import ic
from loguru import logger
import sys
from unsbiobank.entrypoints.mqtt_eventconsumer import HiveMQSubscribe

def bootstrap(
    start_orm: bool = True,
    uow: unit_of_work.AbstractUnitOfWork = unit_of_work.MQTTUnitOfWork("tarpmpdapp03d", 1883),
    #conf=config.create_config("config.json"),
    import_lims = None, 
    event_handlers=handlers.EVENT_HANDLERS,
    command_handlers=handlers.COMMAND_HANDLERS,
    isinitschema: bool = False #used for running on adminschema
) -> messagebus.MessageBus:
    #logger.info(os.getenv("FLASK_ENV"))
    clientsub = HiveMQSubscribe("tarpmpdapp03d", 1883, development=True)
    clientsub.run()
    #with uow: 
        
    dependencies = {"uow": uow}
    injected_event_handlers = {
        event_type: [inject_dependencies(handler, dependencies) for handler in handlers]
        for event_type, handlers in event_handlers.items()
    }
    injected_command_handlers = {
        command_type: inject_dependencies(handler, dependencies)
        for command_type, handler in command_handlers.items()
    }

    bus = messagebus.MessageBus(
        uow=uow,
        event_handlers=injected_event_handlers,
        command_handlers=injected_command_handlers,
    )
    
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
