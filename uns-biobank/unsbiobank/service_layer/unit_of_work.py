# pylint: disable=attribute-defined-outside-init
from __future__ import annotations
import abc
from loguru import logger
from icecream import ic
import itertools as it
from unsbiobank.adapters import biobankapi, mqtt_eventpublisher, inventory
from unsbiobank.domain import model


#are we assuming many commands will be entered during the duration 
#in which one is being executed?
#uow will be useful if we have a queue of commands coming in to publish to an endpoint right?
class AbstractUnitOfWork(abc.ABC):
    #biobank: biobankapi.LiconicBioBankAPI
    #mqttpub: mqtt_eventpublisher.HiveMQPublish
    def __init__(self):
        self.biobank = biobankapi.LiconicBioBankAPI()
        self.biobank2 = biobankapi.LiconicBiobankAPI_2()
        # inventory adapters for each Liconic server (0.5ml and 1.9ml)
        self.inventory = inventory.LiconicInventoryAdapter()  # liconicapi1 - TTLSWNPR149153 (0.5ml)
        self.inventory2 = inventory.LiconicInventoryAdapter(env="local")  # Will use liconicapi2 config
        # Override inventory2 to use liconicapi2 (1.9ml server)
        conf2 = inventory.config.configfile.get("local", {}).get("liconicapi2", {})
        if conf2:
            self.inventory2 = inventory.LiconicInventoryAdapter(
                liconic_hostname=conf2.get("hostname"),
                liconic_port=conf2.get("port")
            )
        self.transients = []
        #trying out queue here
        self.biobankqueue = model.BioBankQueue()
        self.biobankwebsocket1 = None
        self.biobankwebsocket2 = None
        
    def __enter__(self) -> AbstractUnitOfWork:
        self.committed = False
        return self

    def __exit__(self, *args):
        #ic(self.committed)
        # if not self.committed:
        #     self.rollback()
        pass

    # def commit(self):
    #     self.committed = True
    #     self._commit()


    def enqueue(self, *messages):
        return self.transients.extend(messages)

    def collect_new_events(self):
        while len(self.transients) > 0:
            yield self.transients.pop(0)

    # @abc.abstractmethod
    # def _commit(self):
    #     raise NotImplementedError
     
     
class MQTTUnitOfWork(AbstractUnitOfWork):
    def __init__(self, *args):
        super().__init__()
        #circular reference for mqtt spb subscriber
        self.spblistener = None
        #placing web sockets for here to use for queue

        
    def __enter__(self) -> AbstractUnitOfWork:
        #self.mqttpub = mqtt_eventpublisher.HiveMQPublish("tarpmpduns04d", 1883)
        super().__enter__()
        return self
        
        
