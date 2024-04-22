import pytest
from unsbiobank.domain import util, commands, udt, events
from icecream import ic  
import json
import xml.etree.ElementTree as ET
import time

@pytest.mark.integration 
@pytest.mark.skip
def test_realbiobank_import(real_client):
    _, bus, evt_stub, cmd_stub, stop = real_client(mqttsub = True)
    with bus.ask("uow") as uow:
        uow.mqttpub.publish_test_import(topic = 'testimport')
        time.sleep(3)
        uow.mqttpub.clear_entry("testimport")
    stop()
    assert False



@pytest.mark.integration 
def test_fakebiobank_import(fake_uow, import_job_json):
    uow = fake_uow
    cmd = commands.ImportCommand("Import", "ADMIN", "A", "1", [udt.Plate('00900935', '', '0')])
    assert isinstance(uow.biobank.importing(cmd).decode(), str)


@pytest.mark.integration
def test_biobank_export(fake_uow):
    uow = fake_uow
    
    assert False
    
@pytest.mark.integration
def test_biobank_pick(fake_uow):
    uow = fake_uow
    
    assert False
    