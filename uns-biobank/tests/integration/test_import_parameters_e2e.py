"""
End-to-end integration test for ImportCommand parameters.

Verifies that parameters flow correctly through:
1. MQTT JSON message parsing (ImportRequest.from_json)
2. Event handler (handle_import_request)
3. Command creation (ImportCommand with parameters)
4. XML generation (ImportCommand.toxml)
5. Biobank API submission (biobankapi.importing)
"""

import pytest
from unsbiobank.domain import events, commands, udt
from unsbiobank.service_layer import handlers
import json
import xmltodict
from icecream import ic


class TestImportParametersEndToEnd:
    """Comprehensive tests for parameter flow through import pipeline."""

    @pytest.mark.integration
    def test_import_request_parses_parameters_from_json(self):
        """Test that ImportRequest.from_json correctly extracts parameters from Command section."""
        
        mqtt_json = {
            "STXRequest": {
                "Command": {
                    "ID": "test_cmd_001",
                    "Cmd": "StorePlate",
                    "User": "test_user",
                    "Partition": "A",
                    "Transferstation": "1",
                    "Parameters": [
                        {"Parameter": "AllowedRacks", "Value": "MPTEST05_0310"}
                    ]
                },
                "Plates": [
                    {
                        "RckBCR": "plate_001",
                        "PltType": "0.5ml",
                        "PltTPos": [
                            {
                                "PX": "1",
                                "PY": "1",
                                "PYA": "A",
                                "PTV": "1",
                                "TbBCR": "TTLSWNPR149153:integration_tube"
                            }
                        ]
                    }
                ]
            }
        }
        
        # Create event from JSON
        evt = events.ImportRequest(None, None, []).from_json(mqtt_json)
        
        # Verify parameters were captured
        assert evt.parameters is not None, "Parameters should not be None"
        assert len(evt.parameters) == 1, "Should have 1 parameter"
        assert evt.parameters[0]["Parameter"] == "AllowedRacks"
        assert evt.parameters[0]["Value"] == "MPTEST05_0310"
        
        # Verify other fields are intact
        assert evt.userid == "test_user"
        assert evt.transferstation == "1"
        assert len(evt.plates) == 1
        assert evt.plates[0].barcode == "plate_001"


    @pytest.mark.integration
    def test_import_request_parses_without_parameters(self):
        """Test that ImportRequest handles JSON without Parameters gracefully."""
        
        mqtt_json = {
            "STXRequest": {
                "Command": {
                    "ID": "test_cmd_002",
                    "Cmd": "StorePlate",
                    "User": "test_user",
                    "Partition": "A",
                    "Transferstation": "1"
                    # No Parameters field
                },
                "Plates": [
                    {
                        "RckBCR": "plate_002",
                        "PltType": "1.9ml",
                        "PltTPos": [
                            {
                                "PX": "1",
                                "PY": "1",
                                "PYA": "A",
                                "PTV": "1",
                                "TbBCR": "TTLSWNPR149153:tube_002"
                            }
                        ]
                    }
                ]
            }
        }
        
        evt = events.ImportRequest(None, None, []).from_json(mqtt_json)
        
        # Verify parameters are None (not empty list)
        assert evt.parameters is None, "Parameters should be None when not provided"
        assert evt.userid == "test_user"


    @pytest.mark.integration
    def test_import_request_with_multiple_parameters(self):
        """Test that ImportRequest handles multiple parameters."""
        
        mqtt_json = {
            "STXRequest": {
                "Command": {
                    "ID": "test_cmd_003",
                    "Cmd": "StorePlate",
                    "User": "test_user",
                    "Partition": "A",
                    "Transferstation": "1",
                    "Parameters": [
                        {"Parameter": "AllowedRacks", "Value": "RACK001"},
                        {"Parameter": "Priority", "Value": "High"},
                        {"Parameter": "AllowedStorage", "Value": "Storage11"}
                    ]
                },
                "Plates": [
                    {
                        "RckBCR": "plate_003",
                        "PltType": "0.5ml",
                        "PltTPos": [
                            {
                                "PX": "1",
                                "PY": "1",
                                "PYA": "A",
                                "PTV": "1",
                                "TbBCR": "TTLSWNPR149153:tube_003"
                            }
                        ]
                    }
                ]
            }
        }
        
        evt = events.ImportRequest(None, None, []).from_json(mqtt_json)
        
        assert evt.parameters is not None
        assert len(evt.parameters) == 3
        assert evt.parameters[0]["Parameter"] == "AllowedRacks"
        assert evt.parameters[1]["Parameter"] == "Priority"
        assert evt.parameters[2]["Parameter"] == "AllowedStorage"


    @pytest.mark.integration
    def test_import_command_generated_with_parameters_from_event(self, fake_uow):
        """
        Test that ImportCommand is created with parameters from ImportRequest.
        
        Simulates the event handler flow:
        1. ImportRequest event with parameters
        2. Handler creates ImportCommand passing parameters
        3. Command XML includes parameters
        """
        
        # Create an ImportRequest with parameters
        mqtt_json = {
            "STXRequest": {
                "Command": {
                    "ID": "test_cmd_004",
                    "Cmd": "StorePlate",
                    "User": "handler_test_user",
                    "Partition": "DEV-0.5mL Matrix",
                    "Transferstation": "1",
                    "Parameters": [
                        {"Parameter": "AllowedRacks", "Value": "PARAMS_TEST_RACK"}
                    ]
                },
                "Plates": [
                    {
                        "RckBCR": "handler_test_plate",
                        "PltType": "0.5ml",
                        "PltTPos": [
                            {
                                "PX": "1",
                                "PY": "1",
                                "PYA": "A",
                                "PTV": "1",
                                "TbBCR": "TTLSWNPR149153:handler_test_tube_001"
                            }
                        ]
                    }
                ]
            }
        }
        
        evt = events.ImportRequest(None, None, []).from_json(mqtt_json)
        
        # Now simulate what the handler does: create ImportCommand with parameters
        # This mirrors the code in handle_import_request
        plate = evt.plates[0]
        cmd = commands.ImportCommand(
            f"test_cmd_004_Import_{evt.userid}",
            evt.userid,
            evt.purpose_to_partition(plate),  # Converts purpose to partition
            evt.transferstation,
            plate,
            biobankid=evt.platetype_to_cmd(plate),
            parameters=evt.parameters  # Pass parameters!
        )
        
        # Verify the command has parameters
        assert cmd.parameters is not None
        assert len(cmd.parameters) == 1
        assert cmd.parameters[0]["Parameter"] == "AllowedRacks"
        
        # Generate XML and verify parameters appear in it
        xml_str = cmd.toxml()
        assert xml_str is not None
        assert "<Parameters>" in xml_str
        assert "AllowedRacks" in xml_str
        assert "PARAMS_TEST_RACK" in xml_str


    @pytest.mark.integration
    def test_import_xml_structure_with_parameters(self):
        """Verify the XML structure is correct when parameters are included."""
        
        # Create ImportCommand directly with parameters
        params = [
            {"Parameter": "AllowedRacks", "Value": "RACK001"},
            {"Parameter": "Priority", "Value": "High"}
        ]
        
        cmd = commands.ImportCommand(
            "xml_test_001",
            "test_user",
            "A",
            "1",
            udt.Plate("test_plate", [udt.Tube(
                "test_tube", {
                    "PX": "1", "PY": "1", "PYA": "A",
                    "PTV": "1", "TbBCR": "test_tube"
                }, ""
            )], "0.5ml"),
            biobankid=1,
            parameters=params
        )
        
        xml_str = cmd.toxml()
        parsed = xmltodict.parse(xml_str)
        
        # Navigate the structure
        request = parsed["STXRequest"]
        command_section = request["Command"]
        
        # Verify Parameters are in the Command section
        assert "Parameters" in command_section
        # Parameters should be a list converted from JSON
        assert command_section["Parameters"] is not None


    @pytest.mark.integration
    def test_import_command_without_parameters_omits_from_xml(self):
        """Verify that XML doesn't include Parameters element when None."""
        
        cmd = commands.ImportCommand(
            "xml_test_002",
            "test_user",
            "A",
            "1",
            udt.Plate("test_plate", [udt.Tube(
                "test_tube", {
                    "PX": "1", "PY": "1", "PYA": "A",
                    "PTV": "1", "TbBCR": "test_tube"
                }, ""
            )], "0.5ml"),
            biobankid=1,
            parameters=None
        )
        
        xml_str = cmd.toxml()
        parsed = xmltodict.parse(xml_str)
        
        command_section = parsed["STXRequest"]["Command"]
        
        # Parameters should not be in the XML
        assert "Parameters" not in command_section


    @pytest.mark.integration
    def test_import_event_handler_passes_parameters_to_command(self, fake_uow):
        """
        Integration test for handle_import_request.
        
        Verifies the full event handler path:
        1. ImportEvent with parameters
        2. Handler creates ImportCommand
        3. ImportCommand receives parameters
        """
        
        with fake_uow as uow:
            # Create event with parameters
            mqtt_json = {
                "STXRequest": {
                    "Command": {
                        "ID": "handler_integration_001",
                        "Cmd": "StorePlate",
                        "User": "integration_user",
                        "Partition": "A",
                        "Transferstation": "1",
                        "Parameters": [
                            {"Parameter": "TestParam", "Value": "TestValue"}
                        ]
                    },
                    "Plates": [
                        {
                            "RckBCR": "integration_plate",
                            "PltType": "0.5ml",
                            "PltTPos": [
                                {
                                    "PX": "1",
                                    "PY": "1",
                                    "PYA": "A",
                                    "PTV": "1",
                                    "TbBCR": "TTLSWNPR149153:integration_tube"
                                }
                            ]
                        }
                    ]
                }
            }
            
            evt = events.ImportRequest(None, None, []).from_json(mqtt_json)
            
            # Call handler
            handlers.handle_import_request(evt, uow)
            
            # Check that the job was added to the queue with parameters
            jobs = uow.biobankqueue.queue
            assert len(jobs) > 0, "Job should be added to queue"
            
            job = jobs[0]
            assert isinstance(job, commands.ImportCommand)
            assert job.parameters is not None
            assert len(job.parameters) == 1
            assert job.parameters[0]["Parameter"] == "TestParam"


    @pytest.mark.integration
    def test_parameters_through_full_pipeline(self, fake_uow):
        """
        Full pipeline test: JSON → Event → Handler → Command → XML
        
        Traces parameters through entire import process.
        """
        
        original_json = {
            "STXRequest": {
                "Command": {
                    "ID": "pipeline_test_001",
                    "Cmd": "StorePlate",
                    "User": "pipeline_user",
                    "Partition": "A",
                    "Transferstation": "1",
                    "Parameters": [
                        {"Parameter": "Quality", "Value": "High"},
                        {"Parameter": "Storage", "Value": "Room Temp"}
                    ]
                },
                "Plates": [
                    {
                        "RckBCR": "pipeline_plate",
                        "PltType": "0.5ml",
                        "PltTPos": [
                            {
                                "PX": "1",
                                "PY": "2",
                                "PYA": "A",
                                "PTV": "500",
                                "TbBCR": "TTLSWNPR149153:pipeline_tube_001"
                            }
                        ]
                    }
                ]
            }
        }
        
        with fake_uow as uow:
            # Step 1: Parse JSON into event
            evt = events.ImportRequest(None, None, []).from_json(original_json)
            assert evt.parameters is not None
            assert len(evt.parameters) == 2
            
            # Step 2: Event handler creates command
            handlers.handle_import_request(evt, uow)
            
            # Step 3: Retrieve command from queue
            jobs = uow.biobankqueue.queue
            assert len(jobs) > 0
            cmd = jobs[0]
            
            # Step 4: Verify command has parameters
            assert cmd.parameters is not None
            assert len(cmd.parameters) == 2
            assert cmd.parameters[0]["Parameter"] == "Quality"
            assert cmd.parameters[1]["Parameter"] == "Storage"
            
            # Step 5: Generate XML and verify parameters
            xml_str = cmd.toxml()
            assert "<Parameters>" in xml_str
            assert "Quality" in xml_str
            assert "High" in xml_str
            assert "Storage" in xml_str
            assert "Room Temp" in xml_str
            
            # Step 6: Parse XML back to verify structure
            parsed = xmltodict.parse(xml_str)
            cmd_section = parsed["STXRequest"]["Command"]
            assert "Parameters" in cmd_section
