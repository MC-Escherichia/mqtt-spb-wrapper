"""
Unit tests for handle_multi_pick_request handler.
Tests plate capacity chunking and edge cases.
"""
import pytest
from unittest.mock import MagicMock, patch, call
from loguru import logger
from icecream import ic

from unsbiobank.domain import events, commands
from unsbiobank.service_layer import handlers


# ============================================================================
# Helper Function Tests
# ============================================================================

class TestGetPlateCapacity:
    """Test get_plate_capacity helper function."""
    
    def test_1_9ml_capacity(self):
        """1.9ml plates hold 48 vials."""
        assert handlers.get_plate_capacity("1.9") == 48
        assert handlers.get_plate_capacity("1.9ml") == 48
        assert handlers.get_plate_capacity("Matrix 1.9") == 48
    
    def test_0_5ml_capacity(self):
        """0.5ml plates hold 96 vials."""
        assert handlers.get_plate_capacity("0.5") == 96
        assert handlers.get_plate_capacity("0.5ml") == 96
        assert handlers.get_plate_capacity("Matrix 0.5") == 96
    
    def test_unknown_defaults_to_48(self):
        """Unknown plate types default to 48."""
        assert handlers.get_plate_capacity("unknown") == 48
        assert handlers.get_plate_capacity("") == 48


class TestChunkList:
    """Test chunk_list helper function."""
    
    def test_exact_chunks(self):
        """List divides evenly into chunks."""
        items = list(range(10))
        result = handlers.chunk_list(items, 5)
        assert result == [[0, 1, 2, 3, 4], [5, 6, 7, 8, 9]]
    
    def test_partial_last_chunk(self):
        """Last chunk can be smaller."""
        items = list(range(7))
        result = handlers.chunk_list(items, 3)
        assert result == [[0, 1, 2], [3, 4, 5], [6]]
    
    def test_single_chunk(self):
        """Items fewer than chunk size → single chunk."""
        items = [1, 2, 3]
        result = handlers.chunk_list(items, 10)
        assert result == [[1, 2, 3]]
    
    def test_empty_list(self):
        """Empty list returns empty list."""
        result = handlers.chunk_list([], 5)
        assert result == []
    
    def test_chunk_size_of_one(self):
        """Chunk size of 1 returns list of single-item lists."""
        items = [1, 2, 3]
        result = handlers.chunk_list(items, 1)
        assert result == [[1], [2], [3]]


# ============================================================================
# Multi-Pick Handler Tests
# ============================================================================

class TestHandleMultiPickRequest:
    """Test handle_multi_pick_request handler."""
    
    @pytest.fixture
    def mock_uow(self):
        """Create a mock unit of work with inventory."""
        uow = MagicMock()
        uow.__enter__ = MagicMock(return_value=uow)
        uow.__exit__ = MagicMock(return_value=False)
        uow.biobankqueue = MagicMock()
        uow.inventory = MagicMock()
        return uow
    
    @pytest.fixture
    def sample_tubes(self):
        """Generate sample tube objects (mocked)."""
        def make_tubes(count):
            return [MagicMock(barcode=f"TUBE_{i}") for i in range(count)]
        return make_tubes
    
    def test_empty_tube_groups_aborts(self, mock_uow):
        """Request with no tube groups should abort early."""
        evt = events.MultiPickRequest()
        evt.tube_groups = {}
        evt.target = "Interface1"
        evt.userid = "testuser"
        
        handlers.handle_multi_pick_request(evt, mock_uow)
        
        # Should not call inventory methods
        mock_uow.inventory.get_vials_batch.assert_not_called()
        mock_uow.inventory.get_empty_plate.assert_not_called()
    
    def test_none_tube_groups_aborts(self, mock_uow):
        """Request with None tube groups should abort early."""
        evt = events.MultiPickRequest()
        evt.tube_groups = None
        evt.target = "Interface1"
        evt.userid = "testuser"
        
        handlers.handle_multi_pick_request(evt, mock_uow)
        
        mock_uow.inventory.get_vials_batch.assert_not_called()
    
    def test_single_plate_1_9ml_under_capacity(self, mock_uow, sample_tubes):
        """10 tubes of 1.9ml → 1 plate (capacity 48)."""
        tubes = sample_tubes(10)
        mock_uow.inventory.get_vials_batch.return_value = tubes
        mock_uow.inventory.get_empty_plate.return_value = "PLATE_001"
        
        evt = events.MultiPickRequest()
        evt.tube_groups = {"1.9": [f"BC_{i}" for i in range(10)]}
        evt.target = "Interface1"
        evt.userid = "testuser"
        
        handlers.handle_multi_pick_request(evt, mock_uow)
        
        # Should get one empty plate
        assert mock_uow.inventory.get_empty_plate.call_count == 1
        # Should add one job
        assert mock_uow.biobankqueue.add_job.call_count == 1
    
    def test_multiple_plates_1_9ml_exceeds_capacity(self, mock_uow, sample_tubes):
        """100 tubes of 1.9ml → 3 plates (48 + 48 + 4)."""
        tubes = sample_tubes(100)
        mock_uow.inventory.get_vials_batch.return_value = tubes
        mock_uow.inventory.get_empty_plate.side_effect = ["PLATE_001", "PLATE_002", "PLATE_003"]
        
        evt = events.MultiPickRequest()
        evt.tube_groups = {"1.9": [f"BC_{i}" for i in range(100)]}
        evt.target = "Interface1"
        evt.userid = "testuser"
        
        handlers.handle_multi_pick_request(evt, mock_uow)
        
        # Should request 3 empty plates (100 / 48 = 2.08 → 3 plates)
        assert mock_uow.inventory.get_empty_plate.call_count == 3
        # Should add 3 jobs
        assert mock_uow.biobankqueue.add_job.call_count == 3
    
    def test_single_plate_0_5ml_under_capacity(self, mock_uow, sample_tubes):
        """50 tubes of 0.5ml → 1 plate (capacity 96)."""
        tubes = sample_tubes(50)
        mock_uow.inventory.get_vials_batch.return_value = tubes
        mock_uow.inventory.get_empty_plate.return_value = "PLATE_001"
        
        evt = events.MultiPickRequest()
        evt.tube_groups = {"0.5": [f"BC_{i}" for i in range(50)]}
        evt.target = "Interface1"
        evt.userid = "testuser"
        
        handlers.handle_multi_pick_request(evt, mock_uow)
        
        assert mock_uow.inventory.get_empty_plate.call_count == 1
        assert mock_uow.biobankqueue.add_job.call_count == 1
    
    def test_multiple_plates_0_5ml_exceeds_capacity(self, mock_uow, sample_tubes):
        """200 tubes of 0.5ml → 3 plates (96 + 96 + 8)."""
        tubes = sample_tubes(200)
        mock_uow.inventory.get_vials_batch.return_value = tubes
        mock_uow.inventory.get_empty_plate.side_effect = ["PLATE_001", "PLATE_002", "PLATE_003"]
        
        evt = events.MultiPickRequest()
        evt.tube_groups = {"0.5": [f"BC_{i}" for i in range(200)]}
        evt.target = "Interface1"
        evt.userid = "testuser"
        
        handlers.handle_multi_pick_request(evt, mock_uow)
        
        # 200 / 96 = 2.08 → 3 plates
        assert mock_uow.inventory.get_empty_plate.call_count == 3
        assert mock_uow.biobankqueue.add_job.call_count == 3
    
    def test_mixed_plate_types(self, mock_uow, sample_tubes):
        """Both 1.9ml and 0.5ml tubes in one request."""
        tubes_1_9 = sample_tubes(60)   # 60 tubes → 2 plates (48 + 12)
        tubes_0_5 = sample_tubes(100)  # 100 tubes → 2 plates (96 + 4)
        
        # Mock returns different tubes for each plate type
        mock_uow.inventory.get_vials_batch.side_effect = [tubes_1_9, tubes_0_5]
        mock_uow.inventory.get_empty_plate.side_effect = [
            "PLATE_1_9_001", "PLATE_1_9_002",  # For 1.9ml
            "PLATE_0_5_001", "PLATE_0_5_002"   # For 0.5ml
        ]
        
        evt = events.MultiPickRequest()
        evt.tube_groups = {
            "1.9": [f"BC_1_9_{i}" for i in range(60)],
            "0.5": [f"BC_0_5_{i}" for i in range(100)]
        }
        evt.target = "Interface1"
        evt.userid = "testuser"
        
        handlers.handle_multi_pick_request(evt, mock_uow)
        
        # 2 plates for 1.9ml + 2 plates for 0.5ml = 4 total
        assert mock_uow.inventory.get_empty_plate.call_count == 4
        assert mock_uow.biobankqueue.add_job.call_count == 4
    
    def test_no_empty_plate_available_skips_remaining(self, mock_uow, sample_tubes):
        """If no empty plate found, skip remaining tubes in that group."""
        tubes = sample_tubes(100)  # Would need 3 plates
        mock_uow.inventory.get_vials_batch.return_value = tubes
        # Only 1 plate available, then None
        mock_uow.inventory.get_empty_plate.side_effect = ["PLATE_001", None]
        
        evt = events.MultiPickRequest()
        evt.tube_groups = {"1.9": [f"BC_{i}" for i in range(100)]}
        evt.target = "Interface1"
        evt.userid = "testuser"
        
        handlers.handle_multi_pick_request(evt, mock_uow)
        
        # Should try to get 2 plates before failing
        assert mock_uow.inventory.get_empty_plate.call_count == 2
        # Only 1 job added (first plate succeeded)
        assert mock_uow.biobankqueue.add_job.call_count == 1
    
    def test_no_tubes_found_skips_group(self, mock_uow):
        """If inventory returns no tubes, skip that group."""
        mock_uow.inventory.get_vials_batch.return_value = []
        
        evt = events.MultiPickRequest()
        evt.tube_groups = {"1.9": ["UNKNOWN_BC_1", "UNKNOWN_BC_2"]}
        evt.target = "Interface1"
        evt.userid = "testuser"
        
        handlers.handle_multi_pick_request(evt, mock_uow)
        
        # Should not try to get empty plates
        mock_uow.inventory.get_empty_plate.assert_not_called()
        mock_uow.biobankqueue.add_job.assert_not_called()
    
    def test_exact_capacity_no_remainder(self, mock_uow, sample_tubes):
        """Exactly 48 tubes → exactly 1 plate (no partial)."""
        tubes = sample_tubes(48)
        mock_uow.inventory.get_vials_batch.return_value = tubes
        mock_uow.inventory.get_empty_plate.return_value = "PLATE_001"
        
        evt = events.MultiPickRequest()
        evt.tube_groups = {"1.9": [f"BC_{i}" for i in range(48)]}
        evt.target = "Interface1"
        evt.userid = "testuser"
        
        handlers.handle_multi_pick_request(evt, mock_uow)
        
        assert mock_uow.inventory.get_empty_plate.call_count == 1
        assert mock_uow.biobankqueue.add_job.call_count == 1
    
    def test_exactly_double_capacity(self, mock_uow, sample_tubes):
        """Exactly 96 tubes of 1.9ml → exactly 2 plates."""
        tubes = sample_tubes(96)
        mock_uow.inventory.get_vials_batch.return_value = tubes
        mock_uow.inventory.get_empty_plate.side_effect = ["PLATE_001", "PLATE_002"]
        
        evt = events.MultiPickRequest()
        evt.tube_groups = {"1.9": [f"BC_{i}" for i in range(96)]}
        evt.target = "Interface1"
        evt.userid = "testuser"
        
        handlers.handle_multi_pick_request(evt, mock_uow)
        
        assert mock_uow.inventory.get_empty_plate.call_count == 2
        assert mock_uow.biobankqueue.add_job.call_count == 2


# ============================================================================
# Edge Case Tests
# ============================================================================

class TestMultiPickEdgeCases:
    """Edge case tests for multi-pick functionality."""
    
    @pytest.fixture
    def mock_uow(self):
        uow = MagicMock()
        uow.__enter__ = MagicMock(return_value=uow)
        uow.__exit__ = MagicMock(return_value=False)
        uow.biobankqueue = MagicMock()
        uow.inventory = MagicMock()
        return uow
    
    def test_single_tube(self, mock_uow):
        """Single tube should create single plate."""
        mock_uow.inventory.get_vials_batch.return_value = [MagicMock(barcode="TUBE_1")]
        mock_uow.inventory.get_empty_plate.return_value = "PLATE_001"
        
        evt = events.MultiPickRequest()
        evt.tube_groups = {"1.9": ["BC_1"]}
        evt.target = "Interface1"
        evt.userid = "testuser"
        
        handlers.handle_multi_pick_request(evt, mock_uow)
        
        assert mock_uow.biobankqueue.add_job.call_count == 1
    
    def test_large_batch_stress(self, mock_uow):
        """1000 tubes should create correct number of plates."""
        tubes = [MagicMock(barcode=f"TUBE_{i}") for i in range(1000)]
        mock_uow.inventory.get_vials_batch.return_value = tubes
        # 1000 / 48 = 20.83 → 21 plates needed
        mock_uow.inventory.get_empty_plate.side_effect = [f"PLATE_{i}" for i in range(21)]
        
        evt = events.MultiPickRequest()
        evt.tube_groups = {"1.9": [f"BC_{i}" for i in range(1000)]}
        evt.target = "Interface1"
        evt.userid = "testuser"
        
        handlers.handle_multi_pick_request(evt, mock_uow)
        
        assert mock_uow.inventory.get_empty_plate.call_count == 21
        assert mock_uow.biobankqueue.add_job.call_count == 21
