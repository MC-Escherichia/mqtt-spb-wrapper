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
    
    @abstractmethod
    def _add_job(self, job):
        raise NotImplemented
    
    def add_job(self, job):
        return self._add_job(job)
    
    @abstractmethod
    def _send_job(self):
        raise NotImplemented
    
    def send_job(self):
        return self._send_job()
    

#FIFO queue the implementation of the biobankq
class BioBankQueue(JobQueue):
    def __init__(self):
        super().__init__()
        self.request = ''
        self.queue = []
    
    def _get_job(self):
        if len(self.queue) > 0:
            return self.queue.pop(0)
        else:
            return
    
    def _add_job(self, job):
        self.queue.append(job)
        
    #have threshold of 5 jobs, > 5 wait, <5 send jobs all through
    def _send_job(self):
        if len(self.queue) >= 5:
            
            return None
        else:
            return self.get_job()

#to handle future commands that are in queue to be sent to Liconic API
def dispatch_request():
    return
        
#have a priority queue logic in future for order of jobs

#there will be events for the biobanks reporting that job is finished 

#commands for biobank like going to biobank api and convert from xml to json or publish new job to uns

#use a REDIS connector to take certain events and commands and push to queue which is the mqtt connector
#could publish how much is in the queue, jobs in the queue (next 3 or so) and especially the ordering of these commands

#types of jobs as models

