"""Validation for numbers entered in user forms, not calculated model features."""
import math

def whole_number(value, info):
    if value is None or (info.context or {}).get('saved_profile'):
        return value
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError('Enter a whole number of zero or greater.')
    if isinstance(value, bool) or not math.isfinite(number) or number < 0 or not number.is_integer():
        raise ValueError('Enter a whole number of zero or greater; decimals are not accepted.')
    return value
