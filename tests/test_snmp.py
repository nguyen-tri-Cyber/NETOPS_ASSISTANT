"""SNMP semantics: fixtures are test-only and never seed operational inventory."""
import pytest

from services.monitoring.snmp_collector import counter_rate


def test_rate_uses_elapsed_seconds_and_bits():
    assert counter_rate(100, 200, 10, 64, 1_000_000) == 80


def test_rate_missing_reset_and_impossible_values_are_unknown():
    assert counter_rate(None, 200, 10, 64, 1000) is None
    assert counter_rate(1000, 2, 10, 64, 1000) is None
    assert counter_rate(1, 10000, 1, 32, 1000) is None
    assert counter_rate(1, 2, 0, 64, 1000) is None


def test_32bit_wrap_requires_capacity_and_unambiguous_interval():
    assert counter_rate(2**32-100, 100, 1, 32, 1_000_000) == 1600
    assert counter_rate(2**32-100, 100, 1, 32, None) is None
    assert counter_rate(2**32-100, 100, 60, 32, 1_000_000_000) is None


def test_discontinuity_suppresses_rates():
    assert counter_rate(100, 200, 10, 64, 1000, discontinuity=True) is None
