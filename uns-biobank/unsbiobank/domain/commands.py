import abc
from dataclasses import dataclass, asdict
from typing import List
import sys

class Command(metaclass=abc.ABCMeta):
    pass

#writing events and commands having an event class (internal) and an external event class which specifies the topic (would be a class property) to publish to

@dataclass
class StoreResult(Command):
    pass

@dataclass
class ImportCommand(Command):
    command: str

@dataclass
class ExportCommand(Command):
    pass

@dataclass
class PickCommand(Command):
    pass 

#create classes like import command, export command, pick command as commands
#command as an abstraction of the request/API from UNS
#