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

#need this for case on jobs being in limbo 
@dataclass
class ExpiredJob(Event):
    pass

#TODO: integrate command and handlers to perform import job command and results
#takes mqtt-uns request, processes a import command
@dataclass
class ImportRequest(Event):
    transferstation: str
    purpose: str 
    plates: str
    
    def from_json(self):
        pass
    
    def to_command(self):
        pass

@dataclass
class ExportRequest(Event):
    pass

@dataclass
class PickRequest(Event):
    pass


@dataclass
class ImportResponse(Event):
    id: str
    transferstation: str
    
    def fromxml(self):
        pass
    
    def tojson(self):
        pass

    
#what API posts to us 