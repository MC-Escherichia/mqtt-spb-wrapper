from dataclasses import dataclass, asdict
import abc
from typing import List

#writing events and commands having an event class (internal) and an external event class which specifies the topic (would be a class property) to publish to
class Event:
    pass

@dataclass
class JobResult(Event):
    pass

@dataclass
class CurrentJob(Event):
    pass

#TODO: integrate command and handlers to perform import job command and results
@dataclass
class ImportRequest(Event):
    command: str #= 'Request Plate' 
    username: str
    status: str
    plates: List[str]

@dataclass
class ExportRequest(Event):
    pass

@dataclass
class PickRequest(Event):
    pass


    
#what API posts to us 