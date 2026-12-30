import numpy as np
import pytest

from research.ranking_eval import cohort, digest, matrix, metrics


def test_distinct_peers_and_neighbor_stats_exclude_future_edges() -> None:
    events = [
        ("b", "a", 3, 1),
        ("b", "a", 2, 2),
        ("a", "b", 4, 2),
        ("b", "c", 1, 1),
        ("c", "a", 5, 3),
    ]
    x = matrix(["a", "b", "c", "d"], events, 2)
    np.testing.assert_allclose(x[0], [2, 1, 5, 4, 0.8, 1, 1, 2, 2, 1, 1, 1])
    assert not x[3].any()
    np.testing.assert_array_equal(x, matrix(["a", "b", "c", "d"], events[:-1], 2))


def test_unknown_stays_in_budget_and_mandatory_precedes_tied_scores() -> None:
    scores = np.array([3, 3, 3, 1])
    y = np.array([-1, 1, 0, 0])
    forced = np.array([False, False, False, True])
    material = y == 1
    result = metrics(scores, y, forced, material, material | forced, 2)
    assert result["hits"] == result["recall"] == 0
    assert result["benign"] == result["mandatory"] == 1
    assert result["unknown_fraction"] == 0.5
    assert result["ap"] == 0.5
    assert result["demoted_material"] == result["missed_material"] == 1
    assert result["uniform_tie_hits"] == pytest.approx(1 / 3)
    with pytest.raises(ValueError, match="capacity"):
        metrics(scores, y, material | forced, material, forced, 1)


def test_forward_groups_are_disjoint_and_order_is_auditable() -> None:
    train = cohort(101, 0, 100)
    test = cohort(303, 80, 100)
    assert set(train[0]).isdisjoint(test[0])
    assert digest(test[0]) != digest(test[0][::-1])
    np.testing.assert_array_equal(test[1], cohort(303, 80, 100)[1])
