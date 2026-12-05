import pytest

from scripts.evaluation.stats import (
    compare_pairs,
    exact_sign_test,
    minimum_discordant_pairs,
    percentile,
    wilson_interval,
)


def test_wilson_interval_for_half_of_ten() -> None:
    low, high = wilson_interval(5, 10)

    assert low == pytest.approx(0.2366, abs=1e-3)
    assert high == pytest.approx(0.7634, abs=1e-3)


def test_wilson_interval_never_leaves_zero_and_one() -> None:
    low_none, high_none = wilson_interval(0, 10)
    low_all, high_all = wilson_interval(10, 10)

    assert low_none == 0.0
    assert high_none == pytest.approx(0.2775, abs=1e-3)
    assert high_all == 1.0
    assert low_all == pytest.approx(0.7225, abs=1e-3)


def test_wilson_interval_without_observations_is_the_widest() -> None:
    assert wilson_interval(0, 0) == (0.0, 1.0)


def test_six_discordant_pairs_in_the_same_direction_give_p_of_0_03125() -> None:
    assert exact_sign_test(6, 0) == pytest.approx(0.03125)


def test_five_discordant_pairs_in_the_same_direction_give_p_of_0_0625() -> None:
    assert exact_sign_test(5, 0) == pytest.approx(0.0625)


def test_sign_test_is_symmetric() -> None:
    assert exact_sign_test(2, 7) == exact_sign_test(7, 2)


def test_balanced_pairs_give_p_of_one() -> None:
    assert exact_sign_test(4, 4) == 1.0


def test_no_discordant_pairs_give_p_of_one_without_error() -> None:
    assert exact_sign_test(0, 0) == 1.0


def test_minimum_discordant_pairs_for_five_percent_is_six() -> None:
    assert minimum_discordant_pairs() == 6


def test_five_improvements_are_inconclusive_and_one_more_is_missing() -> None:
    comparison = compare_pairs(5, 0)

    assert comparison.verdict == "inconclusive"
    assert comparison.missing_pairs == 1


def test_no_discordant_pairs_are_inconclusive() -> None:
    comparison = compare_pairs(0, 0)

    assert comparison.verdict == "inconclusive"
    assert comparison.missing_pairs == 6


def test_six_improvements_show_that_the_validator_helps() -> None:
    comparison = compare_pairs(6, 0)

    assert comparison.verdict == "validator_helps"
    assert comparison.missing_pairs == 0


def test_six_worsenings_show_that_the_validator_hurts() -> None:
    assert compare_pairs(0, 6).verdict == "validator_hurts"


def test_many_balanced_pairs_show_no_difference() -> None:
    assert compare_pairs(8, 7).verdict == "no_difference"


def test_median_and_percentile_95_interpolate() -> None:
    values = [10.0, 20.0, 30.0, 40.0, 50.0]

    assert percentile(values, 0.5) == 30.0
    assert percentile(values, 0.95) == pytest.approx(48.0)
    assert percentile([7.0], 0.95) == 7.0


def test_percentile_of_nothing_is_an_error() -> None:
    with pytest.raises(ValueError):
        percentile([], 0.5)
