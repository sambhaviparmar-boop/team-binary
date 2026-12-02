"""Run read-only database-to-model verification for the evaluated Capesize bundle."""

from pathlib import Path

import pandas as pd
import psycopg

from FreightForcasting.forecast_inference import CAPESIZE_MODEL_PATH, ForecastInference
from FreightForcasting.freight_data import (
    CAPE_SOURCE, SERIES_COLUMNS, _database_url, load_freight_observations, load_research_observations,
)
from FreightForcasting.freight_features import (
    FEATURE_COLUMNS, PERIODS, RATE, build_features, build_supervised, chronological_splits,
)


def main():
    live = load_freight_observations(require_capesize=True)
    research = load_research_observations()
    assert len(live) == len(research)
    keys = ["assessment_date", "record_id", *SERIES_COLUMNS]
    proxies = ["bdi_proxy_value", "bpi_proxy_value"]
    fields = [*keys, RATE, *proxies]
    pd.testing.assert_frame_equal(live[fields], research[fields], check_exact=True)

    features = build_features(live)
    supervised = build_supervised(features)
    labels = features[["assessment_date", *SERIES_COLUMNS, RATE]].rename(
        columns={"assessment_date": "target_date"}
    )
    lookup = supervised.merge(labels, on=[*SERIES_COLUMNS, "target_date"], validate="many_to_one")
    assert len(lookup) == len(supervised) and lookup["target"].eq(lookup[RATE]).all()
    for name, frame in chronological_splits(supervised).items():
        assert frame["target_date"].between(*PERIODS[name]).all()
        assert frame["assessment_date"].between(*PERIODS[name]).all()

    model = ForecastInference(CAPESIZE_MODEL_PATH)
    assert model.feature_columns == FEATURE_COLUMNS
    origin = "2025-09-01"
    prediction = model.predict_history(live, origin)
    altered = live.copy()
    altered.loc[altered["assessment_date"].ge(origin), [RATE, *proxies]] *= 10
    pd.testing.assert_frame_equal(prediction, model.predict_history(altered, origin))

    path = Path(__file__).resolve().parent / "data" / "processed" / "capesize_evaluation" / "historical_inference.csv"
    expected = pd.read_csv(path, parse_dates=["assessment_date", "target_date"])
    pooled = ForecastInference(CAPESIZE_MODEL_PATH, use_vessel_calibration=False)
    before = pooled.predict_history(live, origin)
    pd.testing.assert_frame_equal(before, expected, rtol=1e-13, atol=1e-13)
    capesize = prediction["vessel_class"].eq("Capesize")
    pd.testing.assert_frame_equal(prediction.loc[~capesize], before.loc[~capesize], check_exact=True)
    pd.testing.assert_frame_equal(
        prediction.drop(columns="q10_cal"), before.drop(columns="q10_cal"), check_exact=True
    )
    assert prediction.loc[capesize, "q10_cal"].lt(before.loc[capesize, "q10_cal"]).all()
    assert len(prediction) == live.groupby(SERIES_COLUMNS).ngroups * len(model.horizons)
    assert prediction["q10_cal"].gt(0).all()
    assert prediction["q10_cal"].le(prediction["q50_pred"]).all()
    assert prediction["q50_pred"].le(prediction["q90_cal"]).all()

    legacy = ForecastInference()
    original = live.loc[live["vessel_class"].ne("Capesize")]
    legacy_prediction = legacy.predict_history(original, origin)
    assert len(legacy_prediction) == original.groupby(SERIES_COLUMNS).ngroups * len(legacy.horizons)

    with psycopg.connect(_database_url()) as conn, conn.cursor() as cur:
        cur.execute("SET TRANSACTION READ ONLY")
        cur.execute("""
            SELECT conrelid::regclass::text, conname, convalidated FROM pg_constraint
            WHERE contype = 'f' AND conrelid IN (
                'freight_observations'::regclass, 'trade_lanes'::regclass,
                'lane_distances'::regclass, 'ingestion_runs'::regclass
            ) ORDER BY 1, 2
        """)
        constraints = cur.fetchall()
        assert len(constraints) == 8 and all(row[2] for row in constraints), constraints
        cur.execute("""
            SELECT count(*) FROM ingestion_runs r JOIN data_sources s USING (source_id)
            WHERE s.source_name = %s AND r.status = 'success'
        """, (CAPE_SOURCE,))
        assert cur.fetchone()[0] == 1
    print(f"Validated {len(constraints)} foreign key constraints and one successful Capesize import.")
    print(f"Verified {len(prediction)} expanded historical predictions and {len(legacy_prediction)} legacy predictions.")
    print("CSV and DB values, supervised targets, chronological splits and point-in-time features match.")
    print(prediction.loc[prediction["vessel_class"].eq("Capesize"),
                         ["route_id", "commodity", "horizon", "q10_cal", "q50_pred", "q90_cal"]]
          .round(2).to_string(index=False))


if __name__ == "__main__":
    main()
