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
class ImportJob(Event):
    command: str="Retrieve_Plate"
    user: str
    status: str
    plates: List[str]

@dataclass
class ExportJob(Event):
    pass

@dataclass
class PickJob(Event):
    pass


    
