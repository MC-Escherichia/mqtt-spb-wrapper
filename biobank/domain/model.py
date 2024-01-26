from collections import namedtuple
from abc import abstractmethod, ABCMeta
from loguru import logger
from . import commands, events
import sys

#make below abstract
class JobQueue(metaclass=ABCMeta):
    
    @abstractmethod
    def _get_job(self):
        raise NotImplemented
    
    def get_job(self):
        return self._get_job()

#FIFO queue the implementation of the biobankq
class BioBankQueue(JobQueue):
    def __init__(self):
        super().__init__()
        self.queue = []
        
    def get_job(self):
        return self.queue.pop(0)
    
    def add_job(self):
        self.queue.push()
    
        
        
#have a priority queue logic in future for order of jobs

#there will be events for the biobanks reporting that job is finished 

#commands for biobank like going to biobank api and convert from xml to json or publish new job to uns

#use a REDIS connector to take certain events and commands and push to queue which is the mqtt connector
#could publish how much is in the queue, jobs in the queue (next 3 or so) and especially the ordering of these commands

#types of jobs as models
import_job = namedtuple("store_plate", "")
pick_job = namedtuple("pick_tube", "")
export_job = namedtuple("retrieve_plate", "")
#Import = namedtuple("import", "")

