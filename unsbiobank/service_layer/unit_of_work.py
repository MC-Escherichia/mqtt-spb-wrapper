# pylint: disable=attribute-defined-outside-init
from __future__ import annotations
import abc
from loguru import logger
from icecream import ic
import itertools as it
from unsbiobank.adapters import mqtt_eventpublisher


#are we assuming many commands will be entered during the duration 
#in which one is being executed?
#uow will be useful if we have a queue of commands coming in to publish to an endpoint right?
class AbstractUnitOfWork(abc.ABC):
    def __init__(self):
        self.transients = []

    def __enter__(self) -> AbstractUnitOfWork:
        self.committed = False
        return self

    def __exit__(self, *args):
        #ic(self.committed)
        if not self.committed:
            self.rollback()

    # def commit(self):
    #     self.committed = True
    #     self._commit()

    # def expunge(self):
    #      self._expunge()

    def enqueue(self, *messages):
        return self.transients.extend(messages)

    def collect_new_events(self):
        while len(self.transients) > 0:
            yield self.transients.pop(0)

    # @abc.abstractmethod
    # def _commit(self):
    #     raise NotImplementedError

    # @abc.abstractmethod
    # def rollback(self):
    #     raise NotImplementedError

    # @abc.abstractmethod
    # def _expunge(self):
    #      raise NotImplementedError
     
     
class MQTTUnitOfWork(AbstractUnitOfWork):
    def __init__(self, *args):
        super().__init__()
        self.client = mqtt_eventpublisher.HiveMQPublish(*args)
        
        
