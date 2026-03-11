"""
Pure helper functions for multipicker operations.

These functions contain no service-layer dependencies (no unit_of_work, no adapters)
and can be safely imported from the domain layer without circular imports.
"""
from loguru import logger


def get_plate_capacity(plate_type: str) -> int:
    """
    Return the vial capacity for a given plate type.
    
    Args:
        plate_type: Plate type string (e.g., "1.9", "0.5", "1.9ml", "Matrix 0.5")
        
    Returns:
        Vial capacity: 48 for 1.9ml plates, 96 for 0.5ml plates
    """
    if "1.9" in plate_type:
        return 48  # 1.9ml plates hold 48 vials
    elif "0.5" in plate_type or ".5" in plate_type:
        return 96  # 0.5ml plates hold 96 vials
    else:
        logger.warning(f"Unknown plate type '{plate_type}', defaulting to 48 capacity")
        return 48


def chunk_list(items: list, chunk_size: int) -> list:
    """
    Split a list into chunks of specified size.
    
    Args:
        items: List to split
        chunk_size: Maximum items per chunk
        
    Returns:
        List of lists, each containing up to chunk_size items
    """
    return [items[i:i + chunk_size] for i in range(0, len(items), chunk_size)]


def platetype_to_biobankid(plate_type: str) -> int:
    """
    Convert plate type string to Liconic biobank ID.
    
    Args:
        plate_type: Plate type string ("1.9" or "0.5")
        
    Returns:
        Biobank ID: 2 for 1.9ml, 1 for 0.5ml
    """
    if "1.9" in plate_type:
        return 2  # 1.9ml tubes
    elif ".5" in plate_type or "0.5" in plate_type:
        return 1  # 0.5ml tubes
    else:
        logger.warning(f"Unknown plate type '{plate_type}', defaulting to biobank ID 1")
        return 1

