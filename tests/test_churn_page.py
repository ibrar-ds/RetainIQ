"""Isolated Admin scoring, SHAP alignment and page rerun checks."""

from datetime import date
import json
import secrets

import joblib
import numpy as np
import pytest
import sklearn
from scipy.special import expit
from streamlit.testing.v1 import AppTest

from app.db.database import engine_for, migrate
from app.ml import churn_score, train_churn
from app.ml.features import FEATURES
from app.services import auth, churn


def test_bands_and_exposure():
    assert list(map(churn.band, [0.3999, 0.4, 0.7, 0.7001])) == ["Low", "Medium", "Medium", "High"]
    assert churn.exposure(0.6, 100000) == 60000
    assert churn.exposure(0.7, 120000) == 84000
    assert churn.exposure(0.5, 1) == 1


@pytest.fixture
def shop(tmp_path, monkeypatch):
    engine = engine_for(tmp_path / "shop.sqlite3")
    migrate(engine)
    password = secrets.token_urlsafe()
    auth.create_admin(engine, "Owner", password)
    admin = auth.login(engine, "Owner", password)
    auth.create_staff(engine, admin, "Clerk", password)
    staff = auth.login(engine, "Clerk", password)
    monkeypatch.setattr(churn, "MODELS", tmp_path / "models")
    with engine.begin() as conn:
        run = conn.exec_driver_sql
        run("INSERT INTO products(source,code,name) VALUES ('live','P','Bag')")
        run("INSERT INTO customers(source,code,name,phone) VALUES ('live','001','Test Buyer','0123')")
        for i, when in enumerate(["2000-01-01", date.today().isoformat()], 1):
            run("INSERT INTO invoices(source,number,customer_id,issued_at) VALUES ('live',?,1,?)",
                (str(i), when))
            run("""INSERT INTO items(source,invoice_id,product_id,sold_at,description,
                   quantity,unit_millipounds,amount_pence) VALUES ('live',?,1,?,'Bag',1,1000,100)""",
                (i, when))
    yield engine, admin, staff
    engine.dispose()


def _model():
    folder = churn.MODELS / "20261221T010203Z"
    folder.mkdir(parents=True)
    report = dict(run_id=folder.name, selected="logistic",
                  versions={"scikit-learn": sklearn.__version__},
                  metadata=dict(horizon_days=90, features=FEATURES))
    (folder / "report.json").write_text(json.dumps(report))
    x = np.random.default_rng(42).normal(0, 1000, (40, len(FEATURES)))
    model = train_churn.fit("logistic", x, np.arange(40) % 2)
    joblib.dump(model, folder / "pipeline.joblib")
    return folder, model


def test_denial_and_missing_model(shop):
    engine, admin, staff = shop
    for operation in (churn.refresh, churn.snapshot):
        with pytest.raises(PermissionError):
            operation(engine, staff, "live")
    with pytest.raises(ValueError, match="Refresh failed"):
        churn.refresh(engine, admin, "live")
    data = churn.snapshot(engine, admin, "live")
    assert not data["ready"] and not data["rows"]


def test_shap_and_stale_snapshot(shop):
    engine, admin, _ = shop
    folder, model = _model()
    assert churn.refresh(engine, admin, "live") == 1
    data = churn.snapshot(engine, admin, "live")
    row, = data["rows"]
    assert row["spend"] == 100 and not data["stale"]
    table = churn_score._live(engine, date.today())
    x = train_churn.matrix(table)
    assert expit(row["base"] + sum(row["shap"].values())) == pytest.approx(
        model.predict_proba(x)[0, 1], abs=1e-10)
    z = model[:-1].transform(x)
    for j, name in enumerate(FEATURES):
        without = z.copy()
        without[0, j] = 0
        clf = model.named_steps["classifier"]
        delta = clf.decision_function(z)[0] - clf.decision_function(without)[0]
        assert row["shap"][name] == pytest.approx(delta)
        assert data["importance"][name] == pytest.approx(abs(delta))
    assert not churn.snapshot(engine, admin, "retail_ii")["rows"]
    assert churn.matches([row], "0123", row["band"]) == [row]
    assert not churn.matches([row], "absent", "All")
    (folder / "pipeline.joblib").write_bytes(b"invalid fixture")
    with pytest.raises(ValueError):
        churn.refresh(engine, admin, "live")
    stale = churn.snapshot(engine, admin, "live")
    assert stale["stale"] and stale["rows"] == [row]
    with engine.begin() as conn:
        conn.exec_driver_sql("UPDATE customers SET blocked=1,block_reason='review'")
    hidden = churn.snapshot(engine, admin, "live")
    assert not hidden["rows"] and not hidden["importance"]


def test_page_rerun(shop, monkeypatch):
    engine, admin, _ = shop
    _model()
    def forbidden(*args, **kwargs):
        pytest.fail("Unexpected training or scoring")
    monkeypatch.setattr(train_churn, "fit", forbidden)
    app = AppTest.from_string("""
import streamlit as st
from app.components.churn import render
render(st.session_state.engine, st.session_state.token)
""", default_timeout=30)
    app.session_state["engine"] = engine
    app.session_state["token"] = admin
    app.run()
    app.selectbox[0].select("live").run()
    app.button[0].click().run()
    assert not app.exception and app.success and app.dataframe
    monkeypatch.setattr(churn_score, "score", forbidden)
    app.text_input[0].set_value("buyer").run()
    assert not app.exception and app.metric[0].value == "1"
    assert len(app.get("plotly_chart")) == 2
    assert any("Showing 1 of 1 customers" in c.value for c in app.caption)
    assert len(app.metric) == 4
    other = "Low" if app.metric[1].label == "High risk" else "High"
    app.selectbox[1].select(other).run()
    assert not app.exception and "No matching" in app.info[0].value
    assert not app.dataframe and len(app.metric) == 1
    app.selectbox[1].select("All").run()
    assert app.dataframe and len(app.metric) == 4
    app.text_input[0].set_value("nonexistent").run()
    assert not app.exception and "No matching" in app.info[0].value
