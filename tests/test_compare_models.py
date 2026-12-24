from datetime import date

import numpy as np

from app.ml import compare_models as audit


def test_churn_calibration_uses_only_previous_folds():
    rng = np.random.default_rng(42)
    batches = [(rng.normal(size=(30, 3)), np.arange(30) % 2) for _ in range(4)]
    scores = audit.compare_churn(batches)
    assert len(scores) == 12
    first = {r["method"]: r["brier"] for r in scores if r["fold"] == 1}
    assert first["rolling_calibration"] == first["log_natural"]
    assert audit.compare_churn(batches[:-1]) == scores[:8]
    np.testing.assert_allclose(audit._compress(np.array([-2, 0, 2])), [-np.log(3), 0, np.log(3)])


def test_forecast_windows_exclude_partial_day(monkeypatch):
    def predict(history, start, method, demand):
        return np.full(30, 1 if method == "Weekly naive" else 3)

    monkeypatch.setattr(audit.fc, "predict", predict)
    values = np.full(241, 2)
    values[-1] = 9000
    rows = audit.compare_forecasts((date(2020, 1, 1), values, values, {"A": values}))
    assert len({r["origin"] for r in rows}) == 6
    assert len(rows) == 54
    assert all(r["MAE"] == (0 if r["method"] == "blend" else 1) for r in rows)


def test_averages_weight_periods_equally():
    rows = [dict(method="test", origin=day, MAE=value)
            for day, value in [(1, 10), (2, 20), (2, 40)]]
    assert audit.averages(rows, ("MAE",)) == {"test": {"MAE": 20}}
