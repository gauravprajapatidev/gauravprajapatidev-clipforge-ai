import pytest
from clipforge.ranking.scoring import RankingWeights, weighted_score


def test_weighted_score() -> None:
    signals = {
        "hook": 1.0,
        "completeness": 1.0,
        "information_value": 1.0,
        "intensity": 1.0,
        "standalone_context": 1.0,
        "ending": 1.0,
    }
    assert weighted_score(signals, RankingWeights()) == pytest.approx(1.0)


def test_invalid_weights_fail() -> None:
    with pytest.raises(ValueError):
        weighted_score({}, RankingWeights(hook=0.5))
