import itertools

import pytest

from cmon.similarity import condition_tokens, title_similarity
from cmon.synthetic import CATALOG

THRESHOLD = 0.6


def test_wording_from_different_sources_is_the_same_condition():
    assert title_similarity("Database connection pool exhausted",
                            "DB connection pool exhausted on jo-amm-db01", "jo-amm-db01") == 1.0
    assert title_similarity("High CPU usage", "CPU utilization above 95%") == 1.0


def test_different_conditions_are_not_the_same():
    assert title_similarity("High CPU usage", "Memory usage high") < THRESHOLD
    assert title_similarity("Database connection pool exhausted", "Replication lag high") < THRESHOLD


def test_resource_id_and_numbers_are_ignored():
    assert condition_tokens("CPU 97% on jo-amm-srv01", "jo-amm-srv01") == condition_tokens("CPU 91%")


@pytest.mark.parametrize("category", list(CATALOG))
def test_catalog_variants_match_within_and_not_across_conditions(category):
    """The generator's rewordings must be recognised as one condition, and
    different conditions in the same category must stay apart."""
    _, conditions = CATALOG[category]
    for variants in conditions.values():
        for a, b in itertools.combinations(variants, 2):
            assert title_similarity(a, b) >= THRESHOLD, (a, b)
    for (_, va), (_, vb) in itertools.combinations(conditions.items(), 2):
        for a in va:
            for b in vb:
                assert title_similarity(a, b) < THRESHOLD, (a, b)
