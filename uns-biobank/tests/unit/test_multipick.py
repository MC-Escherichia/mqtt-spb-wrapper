"""
Extended unit tests for multipick functionality.

Covers: helpers, position allocation, handler chunking, edge cases,
serialization, sequential-state, and input validation.
"""
import pytest
import json
from unittest.mock import MagicMock, patch, call
from loguru import logger
from icecream import ic

from unsbiobank.domain import events, commands
from unsbiobank.domain import multipick_helpers as mh
from unsbiobank.domain.position_allocator import (
    TubePosition,
    DestinationPlate,
    PositionAllocator,
    create_allocator_for_pick_job,
    get_plate_config,
    validate_tube_plate_compatibility,
    PLATE_CONFIGS,
    NoEmptyPlatesError,
)
from unsbiobank.service_layer import handlers


# ============================================================================
# Helpers: mock inventory callback (mirrors test_pick_positions.py pattern)
# ============================================================================

def _mock_inventory_callback(plates_by_type=None):
    """Return a get_empty_plate callback that yields from per-type lists."""
    if plates_by_type is None:
        plates_by_type = {
            "0.5ml": [f"PLT05_{i:03d}" for i in range(1, 200)],
            "1.9ml": [f"PLT19_{i:03d}" for i in range(1, 200)],
        }
    counters = {pt: 0 for pt in plates_by_type}

    def _cb(plate_type, interface):
        if plate_type not in counters:
            counters[plate_type] = 0
        pool = plates_by_type.get(plate_type, [])
        idx = counters[plate_type]
        if idx < len(pool):
            counters[plate_type] += 1
            return pool[idx]
        return None

    return _cb


# ============================================================================
# Fixtures
# ============================================================================

@pytest.fixture
def mock_uow():
    """Minimal mock unit-of-work matching existing test style."""
    uow = MagicMock()
    uow.__enter__ = MagicMock(return_value=uow)
    uow.__exit__ = MagicMock(return_value=False)
    uow.biobankqueue = MagicMock()
    uow.inventory = MagicMock()
    return uow


@pytest.fixture
def make_tubes():
    """Factory returning list of mock tube objects with barcode attr."""
    def _factory(count, prefix="TUBE"):
        return [MagicMock(barcode=f"{prefix}_{i}") for i in range(count)]
    return _factory


@pytest.fixture
def multi_evt():
    """Factory for a MultiPickRequest with sensible defaults."""
    def _factory(tube_groups, target="Interface1", userid="testuser",
                 source_partition=None):
        evt = events.MultiPickRequest()
        evt.tube_groups = tube_groups
        evt.target = target
        evt.userid = userid
        evt.source_partition = source_partition
        return evt
    return _factory


# ============================================================================
# 1. multipick_helpers — get_plate_capacity
# ============================================================================

class TestGetPlateCapacityExtended:

    # known 1.9ml aliases
    def test_1_9_plain(self):
        assert mh.get_plate_capacity("1.9") == 48

    def test_1_9ml_suffix(self):
        assert mh.get_plate_capacity("1.9ml") == 48

    def test_1_9_embedded(self):
        assert mh.get_plate_capacity("FluidX 1.9ml CryoVial") == 48

    # known 0.5ml aliases
    def test_0_5_plain(self):
        assert mh.get_plate_capacity("0.5") == 96

    def test_0_5ml_suffix(self):
        assert mh.get_plate_capacity("0.5ml") == 96

    def test_0_5_embedded(self):
        assert mh.get_plate_capacity("Matrix 0.5 Deep") == 96

    # unknown defaults
    def test_unknown_string_defaults_48(self):
        assert mh.get_plate_capacity("RANDOMTYPE") == 48

    # empty string
    def test_empty_string_defaults_48(self):
        assert mh.get_plate_capacity("") == 48


# ============================================================================
# 2. multipick_helpers — chunk_list
# ============================================================================

class TestChunkListExtended:

    # chunk_size larger than list
    def test_large_chunk_size(self):
        assert mh.chunk_list([1, 2], 100) == [[1, 2]]

    # chunk_size equals list length
    def test_exact_fit(self):
        assert mh.chunk_list([1, 2, 3], 3) == [[1, 2, 3]]

    # chunk_size of 1
    def test_chunk_one(self):
        assert mh.chunk_list([10, 20], 1) == [[10], [20]]

    # empty list
    def test_empty(self):
        assert mh.chunk_list([], 5) == []

    # partial remainder
    def test_remainder(self):
        result = mh.chunk_list(list(range(10)), 3)
        assert len(result) == 4
        assert result[-1] == [9]


# ============================================================================
# 3. multipick_helpers — platetype_to_biobankid
# ============================================================================

class TestPlatetypeToBiobankid:

    # 1.9ml -> 2
    def test_1_9(self):
        assert mh.platetype_to_biobankid("1.9") == 2

    # 0.5ml -> 1
    def test_0_5(self):
        assert mh.platetype_to_biobankid("0.5") == 1

    # unknown -> default 1
    def test_unknown_defaults_1(self):
        assert mh.platetype_to_biobankid("???") == 1


# ============================================================================
# 4. PositionAllocator — extended allocation scenarios
# ============================================================================

class TestPositionAllocatorExtended:

    # first tube always A1
    def test_first_position_is_a1(self):
        alloc = PositionAllocator(plate_type="0.5ml",
                                  get_empty_plate_callback=_mock_inventory_callback())
        pos = alloc.allocate_tubes(["T1"])
        assert (pos[0].px, pos[0].pya) == (1, "A")

    # row wrap on 1.9ml (8 cols) → 9th tube is B1
    def test_row_wrap_1_9ml(self):
        alloc = PositionAllocator(plate_type="1.9ml",
                                  get_empty_plate_callback=_mock_inventory_callback())
        tubes = [f"T{i}" for i in range(9)]
        positions = alloc.allocate_tubes(tubes)
        assert positions[8].pya == "B"
        assert positions[8].px == 1

    # 48 tubes exactly fills one 1.9ml plate — no overflow
    def test_exact_plate_fill_no_overflow(self):
        cb = _mock_inventory_callback({"1.9ml": ["P1", "P2"]})
        alloc = PositionAllocator(plate_type="1.9ml",
                                  get_empty_plate_callback=cb)
        alloc.allocate_tubes([f"T{i}" for i in range(48)])
        assert len(alloc.plates) == 1

    # 49 tubes → overflow to second plate
    def test_overflow_at_49_tubes(self):
        cb = _mock_inventory_callback({"1.9ml": ["P1", "P2"]})
        alloc = PositionAllocator(plate_type="1.9ml",
                                  get_empty_plate_callback=cb)
        alloc.allocate_tubes([f"T{i}" for i in range(49)])
        assert len(alloc.plates) == 2

    # duplicate barcode returns same position
    def test_duplicate_barcode_idempotent(self):
        alloc = PositionAllocator(plate_type="0.5ml",
                                  get_empty_plate_callback=_mock_inventory_callback())
        p1 = alloc.allocate_tubes(["DUP"])
        p2 = alloc.allocate_tubes(["DUP", "NEW"])
        assert p1[0].px == p2[0].px and p1[0].py == p2[0].py

    # type mismatch raises ValueError
    def test_type_mismatch_raises(self):
        alloc = PositionAllocator(plate_type="0.5ml",
                                  get_empty_plate_callback=_mock_inventory_callback())
        with pytest.raises(ValueError, match="cannot go in"):
            alloc.allocate_tubes(["T1"], tube_type="1.9ml")

    # callback returns None → allocator falls back to plate separator
    def test_callback_exhausted_falls_back_to_separator(self):
        cb = _mock_inventory_callback({"0.5ml": []})  # empty pool
        alloc = PositionAllocator(plate_type="0.5ml",
                                  get_empty_plate_callback=cb)
        pos = alloc.allocate_tubes(["T1"])
        # separator format is used as fallback
        assert pos[0].plate_barcode == "[Plate1]"

    # clear resets state
    def test_clear_resets(self):
        alloc = PositionAllocator(plate_type="0.5ml",
                                  get_empty_plate_callback=_mock_inventory_callback())
        alloc.allocate_tubes(["T1", "T2"])
        alloc.clear()
        assert len(alloc.plates) == 0
        assert len(alloc.tube_positions) == 0

    # validate_all on freshly allocated positions passes
    def test_validate_all_passes(self):
        alloc = PositionAllocator(plate_type="0.5ml",
                                  get_empty_plate_callback=_mock_inventory_callback())
        alloc.allocate_tubes(["T1", "T2", "T3"])
        ok, errs = alloc.validate_all()
        assert ok is True and errs == []


# ============================================================================
# 5. DestinationPlate — extended tests
# ============================================================================

class TestDestinationPlateExtended:

    # 1.9ml plate capacity
    def test_1_9ml_capacity_is_48(self):
        plate = DestinationPlate(barcode="X", plate_type="1.9ml")
        assert plate.capacity == 48

    # 0.5ml plate capacity
    def test_0_5ml_capacity_is_96(self):
        plate = DestinationPlate(barcode="X", plate_type="0.5ml")
        assert plate.capacity == 96

    # available_count decreases after allocation
    def test_available_count_decreases(self):
        plate = DestinationPlate(barcode="X", plate_type="1.9ml")
        plate.allocate_position(1, 1)
        assert plate.available_count == 47

    # already-allocated position returns False
    def test_double_allocate_returns_false(self):
        plate = DestinationPlate(barcode="X")
        plate.allocate_position(3, 3)
        assert plate.allocate_position(3, 3) is False

    # clear brings plate back to full capacity
    def test_clear_restores_capacity(self):
        plate = DestinationPlate(barcode="X", plate_type="1.9ml")
        for i in range(10):
            plate.allocate_position(i % 8 + 1, i // 8 + 1)
        plate.clear()
        assert plate.available_count == 48


# ============================================================================
# 6. TubePosition — extended validation
# ============================================================================

class TestTubePositionExtended:

    # valid 1.9ml position
    def test_valid_1_9ml(self):
        pos = TubePosition(tube_barcode="T", plate_barcode="P",
                           px=8, py=6, pya="F", plate_type="1.9ml")
        ok, err = pos.validate()
        assert ok is True

    # px out of range for 1.9ml (max 8 cols)
    def test_px_out_of_range_1_9ml(self):
        pos = TubePosition(tube_barcode="T", plate_barcode="P",
                           px=9, py=1, pya="A", plate_type="1.9ml")
        ok, err = pos.validate()
        assert ok is False and "Invalid PX" in err

    # pya out of range for 1.9ml (max F)
    def test_pya_out_of_range_1_9ml(self):
        pos = TubePosition(tube_barcode="T", plate_barcode="P",
                           px=1, py=1, pya="G", plate_type="1.9ml")
        ok, err = pos.validate()
        assert ok is False and "Invalid PYA" in err

    # to_dict round-trip
    def test_to_dict_keys(self):
        pos = TubePosition("T", "P", 2, 3, "C")
        d = pos.to_dict()
        assert set(d.keys()) == {"Tube", "PltBCR", "PltPos"}
        assert d["PltPos"]["PX"] == "2"


# ============================================================================
# 7. validate_tube_plate_compatibility
# ============================================================================

class TestTubePlateCompat:

    # matching types
    def test_matching_0_5(self):
        ok, _ = validate_tube_plate_compatibility("0.5ml", "0.5")
        assert ok is True

    def test_matching_1_9(self):
        ok, _ = validate_tube_plate_compatibility("1.9ml", "1.9ml")
        assert ok is True

    # mismatched types
    def test_mismatch(self):
        ok, msg = validate_tube_plate_compatibility("1.9ml", "0.5ml")
        assert ok is False and "cannot go in" in msg

    # unknown tube type
    def test_unknown_tube(self):
        ok, msg = validate_tube_plate_compatibility("WEIRD", "0.5ml")
        assert ok is False and "Unknown tube type" in msg

    # unknown plate type
    def test_unknown_plate(self):
        ok, msg = validate_tube_plate_compatibility("0.5ml", "WEIRD")
        assert ok is False and "Unknown plate type" in msg


# ============================================================================
# 8. create_allocator_for_pick_job factory
# ============================================================================

class TestCreateAllocatorFactory:

    # factory with explicit plate barcode
    def test_with_explicit_plate(self):
        alloc = create_allocator_for_pick_job(
            plate_type="1.9ml", plate_barcode="MY_PLATE")
        assert len(alloc.plates) == 1
        assert alloc.plates[0].barcode == "MY_PLATE"

    # factory without plate barcode starts empty
    def test_without_plate(self):
        alloc = create_allocator_for_pick_job(plate_type="0.5ml")
        assert len(alloc.plates) == 0


# ============================================================================
# 9. MultiPickRequest event — parsing & validation
# ============================================================================

class TestMultiPickRequestParsing:

    # valid JSON round-trip
    def test_valid_json_string(self):
        raw = json.dumps({
            "1.9": ["A", "B"],
            "0.5": ["C"],
            "target": "Interface1",
            "User": "u1"
        })
        evt = events.MultiPickRequest()
        evt.from_json(raw)
        assert evt.tube_groups == {"1.9": ["A", "B"], "0.5": ["C"]}
        assert evt.target == "Interface1"
        assert evt.userid == "u1"

    # dict input works
    def test_dict_input(self):
        evt = events.MultiPickRequest()
        evt.from_json({"1.9": ["X"], "target": "T", "User": "u"})
        assert evt.tube_groups == {"1.9": ["X"]}

    # missing target raises
    def test_missing_target(self):
        evt = events.MultiPickRequest()
        with pytest.raises(ValueError, match="target"):
            evt.from_json({"1.9": ["X"], "User": "u"})

    # no tube groups raises
    def test_no_tube_groups(self):
        evt = events.MultiPickRequest()
        with pytest.raises(ValueError, match="No valid tube groups"):
            evt.from_json({"target": "T", "User": "u"})

    # default user when User key missing
    def test_default_user(self):
        evt = events.MultiPickRequest()
        evt.from_json({"1.9": ["X"], "target": "T"})
        assert evt.userid == "PMPDBiobank_user"

    # source_partition forwarded
    def test_source_partition(self):
        evt = events.MultiPickRequest()
        evt.from_json({"1.9": ["X"], "target": "T", "source_partition": "S1"})
        assert evt.source_partition == "S1"

    # empty list for a plate type is ignored
    def test_empty_tube_list_ignored(self):
        evt = events.MultiPickRequest()
        evt.from_json({"1.9": [], "0.5": ["A"], "target": "T"})
        assert "1.9" not in evt.tube_groups
        assert evt.tube_groups["0.5"] == ["A"]

    # STXRequest wrapper unwrapped
    def test_stx_wrapper(self):
        raw = {"STXRequest": {"1.9": ["A"], "target": "T", "User": "u"}}
        evt = events.MultiPickRequest()
        evt.from_json(raw)
        assert evt.tube_groups == {"1.9": ["A"]}


# ============================================================================
# 10. handle_multi_pick_request — handler-level tests
# ============================================================================

class TestHandleMultiPickHandler:

    @pytest.fixture
    def uow(self):
        u = MagicMock()
        u.__enter__ = MagicMock(return_value=u)
        u.__exit__ = MagicMock(return_value=False)
        u.biobankqueue = MagicMock()
        u.inventory = MagicMock()
        return u

    # empty tube_groups → no jobs queued
    def test_empty_groups_no_jobs(self, uow):
        evt = events.MultiPickRequest()
        evt.tube_groups = {}
        evt.target = "Interface1"
        evt.userid = "u"
        handlers.handle_multi_pick_request(evt, uow)
        uow.biobankqueue.add_job.assert_not_called()

    # None tube_groups → no jobs queued
    def test_none_groups_no_jobs(self, uow):
        evt = events.MultiPickRequest()
        evt.tube_groups = None
        evt.target = "Interface1"
        evt.userid = "u"
        handlers.handle_multi_pick_request(evt, uow)
        uow.biobankqueue.add_job.assert_not_called()

    # 10 tubes 1.9ml → 1 job
    def test_single_plate_1_9(self, uow):
        uow.inventory.get_empty_plate.return_value = "P1"
        evt = events.MultiPickRequest()
        evt.tube_groups = {"1.9": [f"T{i}" for i in range(10)]}
        evt.target = "Interface1"
        evt.userid = "u"
        handlers.handle_multi_pick_request(evt, uow)
        assert uow.biobankqueue.add_job.call_count == 1

    # 100 tubes 1.9ml → 3 jobs (48+48+4)
    def test_multi_plate_1_9(self, uow):
        uow.inventory.get_empty_plate.side_effect = [f"P{i}" for i in range(5)]
        evt = events.MultiPickRequest()
        evt.tube_groups = {"1.9": [f"T{i}" for i in range(100)]}
        evt.target = "Interface1"
        evt.userid = "u"
        handlers.handle_multi_pick_request(evt, uow)
        assert uow.biobankqueue.add_job.call_count == 3

    # 96 tubes 0.5ml → exactly 1 job
    def test_exact_capacity_0_5(self, uow):
        uow.inventory.get_empty_plate.return_value = "P1"
        evt = events.MultiPickRequest()
        evt.tube_groups = {"0.5": [f"T{i}" for i in range(96)]}
        evt.target = "Interface1"
        evt.userid = "u"
        handlers.handle_multi_pick_request(evt, uow)
        assert uow.biobankqueue.add_job.call_count == 1

    # 97 tubes 0.5ml → 2 jobs
    def test_overflow_0_5(self, uow):
        uow.inventory.get_empty_plate.side_effect = [f"P{i}" for i in range(5)]
        evt = events.MultiPickRequest()
        evt.tube_groups = {"0.5": [f"T{i}" for i in range(97)]}
        evt.target = "Interface1"
        evt.userid = "u"
        handlers.handle_multi_pick_request(evt, uow)
        assert uow.biobankqueue.add_job.call_count == 2

    # mixed plate types → correct total jobs
    def test_mixed_types(self, uow):
        uow.inventory.get_empty_plate.side_effect = [f"P{i}" for i in range(10)]
        evt = events.MultiPickRequest()
        # 60 x 1.9 → 2 jobs; 100 x 0.5 → 2 jobs → 4 total
        evt.tube_groups = {
            "1.9": [f"T{i}" for i in range(60)],
            "0.5": [f"T{i}" for i in range(100)],
        }
        evt.target = "Interface1"
        evt.userid = "u"
        handlers.handle_multi_pick_request(evt, uow)
        assert uow.biobankqueue.add_job.call_count == 4

    # single tube → 1 job
    def test_single_tube(self, uow):
        uow.inventory.get_empty_plate.return_value = "P1"
        evt = events.MultiPickRequest()
        evt.tube_groups = {"1.9": ["SOLO"]}
        evt.target = "Interface1"
        evt.userid = "u"
        handlers.handle_multi_pick_request(evt, uow)
        assert uow.biobankqueue.add_job.call_count == 1

    # large batch 1000 tubes (stress)
    def test_large_batch_1000(self, uow):
        uow.inventory.get_empty_plate.side_effect = [f"P{i}" for i in range(25)]
        evt = events.MultiPickRequest()
        evt.tube_groups = {"1.9": [f"T{i}" for i in range(1000)]}
        evt.target = "Interface1"
        evt.userid = "u"
        handlers.handle_multi_pick_request(evt, uow)
        # ceil(1000/48) = 21
        assert uow.biobankqueue.add_job.call_count == 21

    # each queued command is a PickCommand
    def test_queued_commands_are_pick(self, uow):
        uow.inventory.get_empty_plate.return_value = "P"
        evt = events.MultiPickRequest()
        evt.tube_groups = {"0.5": [f"T{i}" for i in range(5)]}
        evt.target = "Interface1"
        evt.userid = "u"
        handlers.handle_multi_pick_request(evt, uow)
        added = uow.biobankqueue.add_job.call_args_list
        for c in added:
            assert isinstance(c[0][0], commands.PickCommand)

    # target interface translation: Interface1 → Interface21 for 1.9
    def test_target_interface_translation_1_9(self, uow):
        uow.inventory.get_empty_plate.return_value = "P"
        evt = events.MultiPickRequest()
        evt.tube_groups = {"1.9": ["T1"]}
        evt.target = "Interface1"
        evt.userid = "u"
        handlers.handle_multi_pick_request(evt, uow)
        cmd = uow.biobankqueue.add_job.call_args[0][0]
        assert cmd.target_interface == "Interface21"

    # target interface translation: Interface1 → Interface11 for 0.5
    def test_target_interface_translation_0_5(self, uow):
        uow.inventory.get_empty_plate.return_value = "P"
        evt = events.MultiPickRequest()
        evt.tube_groups = {"0.5": ["T1"]}
        evt.target = "Interface1"
        evt.userid = "u"
        handlers.handle_multi_pick_request(evt, uow)
        cmd = uow.biobankqueue.add_job.call_args[0][0]
        assert cmd.target_interface == "Interface11"

    # source_partition forwarded to command params
    def test_source_partition_forwarded(self, uow):
        uow.inventory.get_empty_plate.return_value = "P"
        evt = events.MultiPickRequest()
        evt.tube_groups = {"1.9": ["T1"]}
        evt.target = "Interface1"
        evt.userid = "u"
        evt.source_partition = "MyPartition"
        handlers.handle_multi_pick_request(evt, uow)
        cmd = uow.biobankqueue.add_job.call_args[0][0]
        # source partition should appear in parameters
        source_params = [p for p in cmd.parameters
                         if p.get("Parameter") == "Source Partition"]
        assert len(source_params) == 1
        assert source_params[0]["Value"] == "MyPartition"

    # Interface2 for 1.9ml → Interface22
    def test_target_interface_translation_interface2_1_9(self, uow):
        uow.inventory.get_empty_plate.return_value = "P"
        evt = events.MultiPickRequest()
        evt.tube_groups = {"1.9": ["T1"]}
        evt.target = "Interface2"
        evt.userid = "u"
        handlers.handle_multi_pick_request(evt, uow)
        cmd = uow.biobankqueue.add_job.call_args[0][0]
        assert cmd.target_interface == "Interface22"

    # Interface2 for 0.5ml → Interface12
    def test_target_interface_translation_interface2_0_5(self, uow):
        uow.inventory.get_empty_plate.return_value = "P"
        evt = events.MultiPickRequest()
        evt.tube_groups = {"0.5": ["T1"]}
        evt.target = "Interface2"
        evt.userid = "u"
        handlers.handle_multi_pick_request(evt, uow)
        cmd = uow.biobankqueue.add_job.call_args[0][0]
        assert cmd.target_interface == "Interface12"

    # fully qualified Interface21 passed through unchanged
    def test_fully_qualified_interface21_unchanged(self, uow):
        uow.inventory.get_empty_plate.return_value = "P"
        evt = events.MultiPickRequest()
        evt.tube_groups = {"1.9": ["T1"]}
        evt.target = "Interface21"
        evt.userid = "u"
        handlers.handle_multi_pick_request(evt, uow)
        cmd = uow.biobankqueue.add_job.call_args[0][0]
        assert cmd.target_interface == "Interface21"

    # fully qualified Interface11 passed through unchanged
    def test_fully_qualified_interface11_unchanged(self, uow):
        uow.inventory.get_empty_plate.return_value = "P"
        evt = events.MultiPickRequest()
        evt.tube_groups = {"0.5": ["T1"]}
        evt.target = "Interface11"
        evt.userid = "u"
        handlers.handle_multi_pick_request(evt, uow)
        cmd = uow.biobankqueue.add_job.call_args[0][0]
        assert cmd.target_interface == "Interface11"


# ============================================================================
# 11. Sequential state — calling handler twice resets correctly
# ============================================================================

class TestSequentialState:

    @pytest.fixture
    def uow(self):
        u = MagicMock()
        u.__enter__ = MagicMock(return_value=u)
        u.__exit__ = MagicMock(return_value=False)
        u.biobankqueue = MagicMock()
        u.inventory = MagicMock()
        return u

    # two sequential calls accumulate jobs independently
    def test_two_sequential_calls(self, uow):
        uow.inventory.get_empty_plate.return_value = "P"
        for _ in range(2):
            evt = events.MultiPickRequest()
            evt.tube_groups = {"1.9": ["T1"]}
            evt.target = "Interface1"
            evt.userid = "u"
            handlers.handle_multi_pick_request(evt, uow)
        assert uow.biobankqueue.add_job.call_count == 2


# ============================================================================
# 12. Job ID uniqueness across rapid multipick chunks
# ============================================================================

class TestJobIdUniqueness:

    @pytest.fixture
    def uow(self):
        u = MagicMock()
        u.__enter__ = MagicMock(return_value=u)
        u.__exit__ = MagicMock(return_value=False)
        u.biobankqueue = MagicMock()
        u.inventory = MagicMock()
        return u

    # all cmdids from one multipick request are unique
    def test_cmdids_unique_within_request(self, uow):
        uow.inventory.get_empty_plate.side_effect = [f"P{i}" for i in range(10)]
        evt = events.MultiPickRequest()
        evt.tube_groups = {"1.9": [f"T{i}" for i in range(200)]}
        evt.target = "Interface1"
        evt.userid = "u"
        handlers.handle_multi_pick_request(evt, uow)
        ids = [c[0][0].cmdid for c in uow.biobankqueue.add_job.call_args_list]
        assert len(ids) == len(set(ids)), "Duplicate cmdids detected"


# ============================================================================
# 13. _enforce_max_jobid_length helper
# ============================================================================

class TestEnforceMaxJobIdLength:

    # short id unchanged
    def test_short_id_unchanged(self):
        result = handlers._enforce_max_jobid_length("short_id")
        assert result == "short_id"

    # long id truncated to ≤50 chars
    def test_long_id_truncated(self):
        long_id = "02262026_192626_Pick_PMPDBiobank_user_02262026_192626_MultiPick_PMPDBiobank_user_1.9_chunk1"
        result = handlers._enforce_max_jobid_length(long_id, 50)
        assert len(result) <= 50

    # truncated ids remain unique for different inputs
    def test_truncated_ids_unique(self):
        base = "02262026_192626_Pick_PMPDBiobank_user_"
        ids = [handlers._enforce_max_jobid_length(base + f"suffix_{i}", 50) for i in range(20)]
        assert len(ids) == len(set(ids))


# ============================================================================
# 14. Allocator — plate separator fallback (no explicit callback)
# ============================================================================

class TestAllocatorPlateSeparator:

    # without inventory callback, allocator uses [Plate1] separator
    def test_separator_format(self):
        alloc = PositionAllocator(plate_type="0.5ml")
        pos = alloc.allocate_tubes(["T1"])
        assert pos[0].plate_barcode == "[Plate1]"

    # second plate gets [Plate2]
    def test_separator_increments(self):
        alloc = PositionAllocator(plate_type="1.9ml")
        alloc.allocate_tubes([f"T{i}" for i in range(49)])
        barcodes = {p.plate_barcode for p in alloc.get_positions()}
        assert "[Plate1]" in barcodes
        assert "[Plate2]" in barcodes


# ============================================================================
# 15. allocate_with_explicit_plate — overflow to auto plate
# ============================================================================

class TestAllocateExplicitPlateOverflow:

    # explicit plate fills then overflows to auto plate
    def test_overflow_from_explicit(self):
        cb = _mock_inventory_callback({"1.9ml": ["AUTO_P"]})
        alloc = PositionAllocator(plate_type="1.9ml",
                                  get_empty_plate_callback=cb)
        tubes = [f"T{i}" for i in range(50)]
        positions = alloc.allocate_with_explicit_plate(tubes, "EXPLICIT")
        plates_used = {p.plate_barcode for p in positions}
        assert "EXPLICIT" in plates_used
        # overflow plate is either AUTO_P or another auto plate
        assert len(plates_used) == 2


# ============================================================================
# 16. get_plate_config normalisation
# ============================================================================

class TestGetPlateConfig:

    # exact key
    def test_exact_key(self):
        cfg = get_plate_config("0.5ml")
        assert cfg["capacity"] == 96

    # partial match
    def test_partial_match(self):
        cfg = get_plate_config("FluidX 1.9ml CryoVial")
        assert cfg["capacity"] == 48

    # unknown falls back to default 96
    def test_unknown_default(self):
        cfg = get_plate_config("UNKNOWN_TYPE")
        assert cfg["capacity"] == 96  # default is 0.5ml config


# ============================================================================
# 17. MultiPickRequest.platetype_to_cmd
# ============================================================================

class TestMultiPickPlatetypeToCmd:

    def test_1_9_returns_2(self):
        evt = events.MultiPickRequest()
        assert evt.platetype_to_cmd("1.9") == 2

    def test_0_5_returns_1(self):
        evt = events.MultiPickRequest()
        assert evt.platetype_to_cmd("0.5") == 1

    def test_unknown_returns_3(self):
        evt = events.MultiPickRequest()
        assert evt.platetype_to_cmd("nope") == 3


# ============================================================================
# 18. Target interface location variations
# ============================================================================

class TestMultipleTargetLocations:

    @pytest.fixture
    def uow(self):
        u = MagicMock()
        u.__enter__ = MagicMock(return_value=u)
        u.__exit__ = MagicMock(return_value=False)
        u.biobankqueue = MagicMock()
        u.inventory = MagicMock()
        return u

    # single request with mixed 1.9ml and 0.5ml uses server-specific interfaces
    def test_mixed_types_different_servers(self, uow):
        uow.inventory.get_empty_plate.side_effect = [f"P{i}" for i in range(5)]
        evt = events.MultiPickRequest()
        # Both use Interface1 as target, but 1.9 should go to Interface21, 0.5 to Interface11
        evt.tube_groups = {"1.9": ["T1"], "0.5": ["T2"]}
        evt.target = "Interface1"
        evt.userid = "u"
        handlers.handle_multi_pick_request(evt, uow)
        
        jobs = [c[0][0] for c in uow.biobankqueue.add_job.call_args_list]
        assert len(jobs) == 2
        
        # Find the 1.9ml and 0.5ml commands
        job_1_9 = next((j for j in jobs if j.plate_type == "1.9ml"), None)
        job_0_5 = next((j for j in jobs if j.plate_type == "0.5ml"), None)
        
        assert job_1_9 is not None and job_1_9.target_interface == "Interface21"
        assert job_0_5 is not None and job_0_5.target_interface == "Interface11"

    # Interface3 with 1.9ml → Interface23
    def test_interface3_1_9_translates_to_interface23(self, uow):
        uow.inventory.get_empty_plate.return_value = "P"
        evt = events.MultiPickRequest()
        evt.tube_groups = {"1.9": ["T1"]}
        evt.target = "Interface3"
        evt.userid = "u"
        handlers.handle_multi_pick_request(evt, uow)
        cmd = uow.biobankqueue.add_job.call_args[0][0]
        assert cmd.target_interface == "Interface23"

    # Interface3 with 0.5ml → Interface13
    def test_interface3_0_5_translates_to_interface13(self, uow):
        uow.inventory.get_empty_plate.return_value = "P"
        evt = events.MultiPickRequest()
        evt.tube_groups = {"0.5": ["T1"]}
        evt.target = "Interface3"
        evt.userid = "u"
        handlers.handle_multi_pick_request(evt, uow)
        cmd = uow.biobankqueue.add_job.call_args[0][0]
        assert cmd.target_interface == "Interface13"

    # fully qualified Interface12 (0.5ml on server 1) passed through
    def test_fully_qualified_interface12_passed_through(self, uow):
        uow.inventory.get_empty_plate.return_value = "P"
        evt = events.MultiPickRequest()
        evt.tube_groups = {"0.5": ["T1"]}
        evt.target = "Interface12"
        evt.userid = "u"
        handlers.handle_multi_pick_request(evt, uow)
        cmd = uow.biobankqueue.add_job.call_args[0][0]
        assert cmd.target_interface == "Interface12"

    # fully qualified Interface22 (1.9ml on server 2) passed through
    def test_fully_qualified_interface22_passed_through(self, uow):
        uow.inventory.get_empty_plate.return_value = "P"
        evt = events.MultiPickRequest()
        evt.tube_groups = {"1.9": ["T1"]}
        evt.target = "Interface22"
        evt.userid = "u"
        handlers.handle_multi_pick_request(evt, uow)
        cmd = uow.biobankqueue.add_job.call_args[0][0]
        assert cmd.target_interface == "Interface22"

    # multiple chunks of same plate type use same translated interface
    def test_multi_chunk_same_interface(self, uow):
        uow.inventory.get_empty_plate.side_effect = [f"P{i}" for i in range(10)]
        evt = events.MultiPickRequest()
        evt.tube_groups = {"1.9": [f"T{i}" for i in range(100)]}  # 3 chunks
        evt.target = "Interface1"
        evt.userid = "u"
        handlers.handle_multi_pick_request(evt, uow)
        
        jobs = [c[0][0] for c in uow.biobankqueue.add_job.call_args_list]
        assert all(j.target_interface == "Interface21" for j in jobs)

    # target interface appears in command parameters as Target Partition
    def test_target_interface_in_parameters(self, uow):
        uow.inventory.get_empty_plate.return_value = "P"
        evt = events.MultiPickRequest()
        evt.tube_groups = {"1.9": ["T1"]}
        evt.target = "Interface2"
        evt.userid = "u"
        handlers.handle_multi_pick_request(evt, uow)
        cmd = uow.biobankqueue.add_job.call_args[0][0]
        target_params = [p for p in cmd.parameters
                         if p.get("Parameter") == "Target Partition"]
        assert len(target_params) == 1
        assert target_params[0]["Value"] == "Interface22"


# ============================================================================
# 19. Position allocation across different target locations
# ============================================================================

class TestPositionAllocationDifferentLocations:

    # allocator respects target_interface but doesn't affect position logic
    def test_allocator_target_interface_independent(self):
        alloc1 = create_allocator_for_pick_job(
            plate_type="0.5ml",
            target_interface="Interface11"
        )
        alloc2 = create_allocator_for_pick_job(
            plate_type="0.5ml",
            target_interface="Interface12"
        )
        
        pos1 = alloc1.allocate_tubes(["T1", "T2"])
        pos2 = alloc2.allocate_tubes(["T1", "T2"])
        
        # Both should allocate to same positions (position logic is interface-independent)
        assert pos1[0].px == pos2[0].px
        assert pos1[0].pya == pos2[0].pya

    # different targets can use same plate barcode from inventory
    def test_different_targets_same_plate_barcode(self):
        cb = _mock_inventory_callback({"0.5ml": ["SHARED_PLATE"]})
        alloc1 = PositionAllocator(
            plate_type="0.5ml",
            target_interface="Interface11",
            get_empty_plate_callback=cb
        )
        pos = alloc1.allocate_tubes(["T1"])
        assert pos[0].plate_barcode == "SHARED_PLATE"


# ============================================================================
# 20. Flask endpoints — location-based multi-pick routing
# ============================================================================

class TestFlaskMultiPickEndpoints:
    """
    Tests for Flask endpoints validating location-based routing.
    
    These tests focus on endpoint behavior:
    - /pick/multi/<location> validates location against VALID_PICK_LOCATIONS
    - Invalid locations return 400 with helpful error message
    - Valid locations pass through to the handler
    """

    def test_valid_pick_locations_set_exists(self):
        """Verify VALID_PICK_LOCATIONS is defined in flask_app."""
        from unsbiobank.entrypoints.flask_app import create_app
        
        # Import the module to check the locations are defined
        # We check by creating a minimal app and inspecting its endpoints
        import inspect
        from unsbiobank.entrypoints import flask_app
        
        # Get the source code to verify VALID_PICK_LOCATIONS is defined
        source = inspect.getsource(flask_app.create_app)
        assert "VALID_PICK_LOCATIONS" in source
        assert "Interface1" in source
        assert "Storage11" in source

    def test_multi_pick_endpoint_exists(self):
        """Test /pick/multi endpoint exists and returns 200."""
        from unsbiobank.entrypoints.flask_app import create_app
        from unittest.mock import MagicMock, patch
        
        # Create a mock bus to avoid full initialization
        mock_bus = MagicMock()
        mock_uow = MagicMock()
        mock_spblistener = MagicMock()
        
        # Set up the mock chain
        mock_bus.ask.return_value.__enter__ = MagicMock(return_value=mock_uow)
        mock_bus.ask.return_value.__exit__ = MagicMock(return_value=False)
        mock_uow.spblistener = mock_spblistener
        
        app = create_app(bus=mock_bus)
        
        with app.test_client() as client:
            response = client.get('/pick/multi')
            assert response.status_code == 200
            # Should return a plain text message (the original endpoint)
            assert b"multi pick" in response.data.lower()

    def test_multi_pick_with_location_endpoint_exists(self):
        """Test /pick/multi/<location> endpoint exists."""
        from unsbiobank.entrypoints.flask_app import create_app
        from unittest.mock import MagicMock
        
        mock_bus = MagicMock()
        mock_uow = MagicMock()
        mock_spblistener = MagicMock()
        
        mock_bus.ask.return_value.__enter__ = MagicMock(return_value=mock_uow)
        mock_bus.ask.return_value.__exit__ = MagicMock(return_value=False)
        mock_uow.spblistener = mock_spblistener
        
        app = create_app(bus=mock_bus)
        
        with app.test_client() as client:
            response = client.get('/pick/multi/Interface11')
            # Should either return 200 OK  or 500 (if the endpoint exists but has issues)
            # but NOT 404 (which would mean endpoint doesn't exist)
            assert response.status_code != 404

    def test_invalid_location_returns_400(self):
        """Test /pick/multi/<invalid> returns 400 error."""
        from unsbiobank.entrypoints.flask_app import create_app
        from unittest.mock import MagicMock
        
        mock_bus = MagicMock()
        mock_uow = MagicMock()
        mock_spblistener = MagicMock()
        
        mock_bus.ask.return_value.__enter__ = MagicMock(return_value=mock_uow)
        mock_bus.ask.return_value.__exit__ = MagicMock(return_value=False)
        mock_uow.spblistener = mock_spblistener
        
        app = create_app(bus=mock_bus)
        
        with app.test_client() as client:
            response = client.get('/pick/multi/InvalidLocation')
            
            assert response.status_code == 400
            data = json.loads(response.data)
            assert "error" in data
            assert "InvalidLocation" in data["error"]

    def test_invalid_location_response_includes_valid_locations(self):
        """Test 400 error response includes list of valid locations."""
        from unsbiobank.entrypoints.flask_app import create_app
        from unittest.mock import MagicMock
        
        mock_bus = MagicMock()
        mock_uow = MagicMock()
        mock_spblistener = MagicMock()
        
        mock_bus.ask.return_value.__enter__ = MagicMock(return_value=mock_uow)
        mock_bus.ask.return_value.__exit__ = MagicMock(return_value=False)
        mock_uow.spblistener = mock_spblistener
        
        app = create_app(bus=mock_bus)
        
        with app.test_client() as client:
            response = client.get('/pick/multi/BadLocation')
            
            assert response.status_code == 400
            data = json.loads(response.data)
            assert "valid_locations" in data
            
            # Check for known valid locations in the list
            valid_locs = data["valid_locations"]
            assert "Interface1" in valid_locs or "Interface11" in valid_locs
            assert isinstance(valid_locs, list)

    def test_valid_interface1_location_returns_200(self):
        """Test /pick/multi/Interface1 returns 200 OK."""
        from unsbiobank.entrypoints.flask_app import create_app
        from unittest.mock import MagicMock
        
        mock_bus = MagicMock()
        mock_uow = MagicMock()
        mock_spblistener = MagicMock()
        
        mock_bus.ask.return_value.__enter__ = MagicMock(return_value=mock_uow)
        mock_bus.ask.return_value.__exit__ = MagicMock(return_value=False)
        mock_uow.spblistener = mock_spblistener
        
        app = create_app(bus=mock_bus)
        
        with app.test_client() as client:
            response = client.get('/pick/multi/Interface1')
            
            assert response.status_code == 200
            data = json.loads(response.data)
            assert data.get("status") == "ok"

    def test_valid_interface11_location_returns_200(self):
        """Test /pick/multi/Interface11 (fully qualified) returns 200 OK."""
        from unsbiobank.entrypoints.flask_app import create_app
        from unittest.mock import MagicMock
        
        mock_bus = MagicMock()
        mock_uow = MagicMock()
        mock_spblistener = MagicMock()
        
        mock_bus.ask.return_value.__enter__ = MagicMock(return_value=mock_uow)
        mock_bus.ask.return_value.__exit__ = MagicMock(return_value=False)
        mock_uow.spblistener = mock_spblistener
        
        app = create_app(bus=mock_bus)
        
        with app.test_client() as client:
            response = client.get('/pick/multi/Interface11')
            
            assert response.status_code == 200

    def test_valid_storage11_location_returns_200(self):
        """Test /pick/multi/Storage11 returns 200 OK."""
        from unsbiobank.entrypoints.flask_app import create_app
        from unittest.mock import MagicMock
        
        mock_bus = MagicMock()
        mock_uow = MagicMock()
        mock_spblistener = MagicMock()
        
        mock_bus.ask.return_value.__enter__ = MagicMock(return_value=mock_uow)
        mock_bus.ask.return_value.__exit__ = MagicMock(return_value=False)
        mock_uow.spblistener = mock_spblistener
        
        app = create_app(bus=mock_bus)
        
        with app.test_client() as client:
            response = client.get('/pick/multi/Storage11')
            
            assert response.status_code == 200

    def test_all_generic_locations_valid(self):
        """Test all generic locations (Interface1, Interface2) return 200."""
        from unsbiobank.entrypoints.flask_app import create_app
        from unittest.mock import MagicMock
        
        mock_bus = MagicMock()
        mock_uow = MagicMock()
        mock_spblistener = MagicMock()
        
        mock_bus.ask.return_value.__enter__ = MagicMock(return_value=mock_uow)
        mock_bus.ask.return_value.__exit__ = MagicMock(return_value=False)
        mock_uow.spblistener = mock_spblistener
        
        app = create_app(bus=mock_bus)
        
        generic_locations = ["Interface1", "Interface2"]
        
        with app.test_client() as client:
            for location in generic_locations:
                response = client.get(f'/pick/multi/{location}')
                assert response.status_code == 200, f"Location {location} should be valid"

    def test_all_qualified_interface_locations_valid(self):
        """Test all fully qualified interface locations return 200."""
        from unsbiobank.entrypoints.flask_app import create_app
        from unittest.mock import MagicMock
        
        mock_bus = MagicMock()
        mock_uow = MagicMock()
        mock_spblistener = MagicMock()
        
        mock_bus.ask.return_value.__enter__ = MagicMock(return_value=mock_uow)
        mock_bus.ask.return_value.__exit__ = MagicMock(return_value=False)
        mock_uow.spblistener = mock_spblistener
        
        app = create_app(bus=mock_bus)
        
        qualified_interfaces = ["Interface11", "Interface12", "Interface21", "Interface22"]
        
        with app.test_client() as client:
            for location in qualified_interfaces:
                response = client.get(f'/pick/multi/{location}')
                assert response.status_code == 200, f"Location {location} should be valid"

    def test_all_storage_locations_valid(self):
        """Test all storage locations return 200."""
        from unsbiobank.entrypoints.flask_app import create_app
        from unittest.mock import MagicMock
        
        mock_bus = MagicMock()
        mock_uow = MagicMock()
        mock_spblistener = MagicMock()
        
        mock_bus.ask.return_value.__enter__ = MagicMock(return_value=mock_uow)
        mock_bus.ask.return_value.__exit__ = MagicMock(return_value=False)
        mock_uow.spblistener = mock_spblistener
        
        app = create_app(bus=mock_bus)
        
        storage_locations = ["Storage11", "Storage12", "Storage21", "Storage22"]
        
        with app.test_client() as client:
            for location in storage_locations:
                response = client.get(f'/pick/multi/{location}')
                assert response.status_code == 200, f"Location {location} should be valid"

    def test_response_message_includes_location(self):
        """Test success response message includes the target location."""
        from unsbiobank.entrypoints.flask_app import create_app
        from unittest.mock import MagicMock
        
        mock_bus = MagicMock()
        mock_uow = MagicMock()
        mock_spblistener = MagicMock()
        
        mock_bus.ask.return_value.__enter__ = MagicMock(return_value=mock_uow)
        mock_bus.ask.return_value.__exit__ = MagicMock(return_value=False)
        mock_uow.spblistener = mock_spblistener
        
        app = create_app(bus=mock_bus)
        
        with app.test_client() as client:
            response = client.get('/pick/multi/Interface21')
            
            assert response.status_code == 200
            data = json.loads(response.data)
            assert "Interface21" in data.get("message", "")

    def test_valid_location_passes_target_to_publisher(self):
        """Test that valid location is passed to publish_spb_multi_pick."""
        from unsbiobank.entrypoints.flask_app import create_app
        from unittest.mock import MagicMock, call
        
        mock_bus = MagicMock()
        mock_uow = MagicMock()
        mock_spblistener = MagicMock()
        
        mock_bus.ask.return_value.__enter__ = MagicMock(return_value=mock_uow)
        mock_bus.ask.return_value.__exit__ = MagicMock(return_value=False)
        mock_uow.spblistener = mock_spblistener
        
        app = create_app(bus=mock_bus)
        
        with app.test_client() as client:
            # Test that Storage11 is passed to the handler
            response = client.get('/pick/multi/Storage11')
            assert response.status_code == 200
            
            # Verify the publisher was called
            assert mock_spblistener.publish_spb_multi_pick.called
            # Get the call arguments
            call_kwargs = mock_spblistener.publish_spb_multi_pick.call_args[1]
            assert call_kwargs.get("target") == "Storage11"
