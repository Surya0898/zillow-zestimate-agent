"""
validator.py
------------
Validates that a Zestimate result belongs to the requested address.

Zillow sometimes returns a "nearest match" when an exact address isn't found.
Without validation, the agent would silently return the wrong property's value.
"""

import re
import logging
from typing import Optional

log = logging.getLogger(__name__)


def house_number(address: str) -> Optional[str]:
    """Extract the leading house number from an address string."""
    m = re.match(r'^\s*(\d+)', address.strip())
    return m.group(1) if m else None


def zipcode(address: str) -> Optional[str]:
    """Extract a 5-digit zip code from an address string."""
    m = re.search(r'\b(\d{5})\b', address)
    return m.group(1) if m else None


def address_matches(zillow_addr: dict, input_address: str) -> bool:
    """
    Return True if the Zillow address dict is a valid match for the input.

    Checks house number first (strongest signal), then zip code.
    Returns True if there is not enough data to compare (benefit of the doubt).
    """
    zillow_street = str(zillow_addr.get("streetAddress", "")).strip()
    zillow_zip    = str(zillow_addr.get("zipcode", "")).strip()

    if not zillow_street and not zillow_zip:
        return True  # no data to compare

    input_num  = house_number(input_address)
    zillow_num = house_number(zillow_street)

    if input_num and zillow_num and input_num != zillow_num:
        log.warning(
            "Address mismatch — Zillow returned '%s' but input house number is '%s'",
            zillow_street, input_num,
        )
        return False

    input_zip = zipcode(input_address)
    if input_zip and zillow_zip and input_zip != zillow_zip:
        log.warning(
            "Address mismatch — Zillow zip '%s' does not match input zip '%s'",
            zillow_zip, input_zip,
        )
        return False

    return True
