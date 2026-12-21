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


# --- regression: vague titles (fix 1) ----------------------------------------

def test_vague_titles_with_no_meaningful_words_do_not_match_each_other():
    # Both titles reduce to nothing once severity words and numbers are removed.
    assert title_similarity("CRITICAL ALERT 95%", "High threshold exceeded", "jo-amm-srv01") == 0.0


def test_identical_vague_titles_still_match():
    assert title_similarity("CRITICAL ALERT 95%", "critical alert: 95 %", "jo-amm-srv01") == 1.0
    assert title_similarity("CRITICAL ALERT jo-amm-srv01", "Critical alert", "jo-amm-srv01") == 1.0
    # Any other word difference, even filler such as "on", keeps vague titles apart.
    assert title_similarity("CRITICAL ALERT on jo-amm-srv01", "Critical alert", "jo-amm-srv01") == 0.0


def test_vague_title_does_not_match_a_specific_title():
    assert title_similarity("CRITICAL ALERT 95%", "High CPU usage", "jo-amm-srv01") == 0.0


def test_empty_token_sets_never_match():
    from cmon.similarity import jaccard
    assert jaccard(frozenset(), frozenset()) == 0.0


# --- regression: resource ID removed only as a whole word (fix 2) ------------

def test_resource_id_is_not_removed_from_inside_longer_words():
    assert "webhook" in condition_tokens("Webhook delivery failed", "web")
    assert "mongodb" in condition_tokens("MongoDB down", "db")


def test_resource_id_is_still_removed_as_a_whole_word():
    assert condition_tokens("High CPU on jo-amm-srv01.", "jo-amm-srv01") == condition_tokens("High CPU")
    assert condition_tokens("web: delivery failed", "web") == condition_tokens("Delivery failed")
