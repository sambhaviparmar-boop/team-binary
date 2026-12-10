"""Export an offline forecast from verified CSV observations."""

import argparse
import json
from pathlib import Path

from .csv_provider import FROZEN_V2_PATH, SCRIPTS, HistoricalCSVProvider, ResearchCSVProvider
from .forecast_contract import validate_offline_output
from .inference import DateIndependentInference, calendar_date
from .provider import HERE


FORECAST_OUTPUT = HERE.parent / "data" / "simulated_live" / "phase_4a" / "forecasts"


def export_forecasts(forecasts, directory):
    validate_offline_output(forecasts)
    metadata = forecasts[["forecast_origin", "observation_cutoff", "data_provider_version"]].drop_duplicates()
    if len(metadata) != 1:
        raise ValueError("Each export requires exactly one forecast origin, cutoff and provider version.")
    origin, cutoff = (calendar_date(value).date().isoformat() for value in metadata.iloc[0, :2])
    status = forecasts["forecast_status"].unique()
    if len(status) != 1:
        raise ValueError("Each export requires exactly one forecast status.")
    stem = f"{status[0].lower()}_{origin}_asof_{cutoff}"
    directory.mkdir(parents=True, exist_ok=True)
    outputs = [directory / f"{stem}.csv", directory / f"{stem}.json"]
    contents = [forecasts.to_csv(index=False, lineterminator="\n"),
                json.dumps(forecasts.to_dict(orient="records"), indent=2, allow_nan=False) + "\n"]
    if any(path.exists() for path in outputs):
        raise FileExistsError("Forecast export already exists. Use a new output directory.")
    created = []
    try:
        for path, content in zip(outputs, contents):
            with path.open("x", encoding="utf-8", newline="\n") as handle:
                created.append(path)
                handle.write(content)
    except OSError:
        for path in created:
            path.unlink()
        raise
    return outputs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", required=True, help="Forecast origin in YYYY-MM-DD format.")
    parser.add_argument("--cutoff", required=True, help="Inclusive observation cutoff in YYYY-MM-DD format.")
    parser.add_argument("--provider", required=True, choices=("historical", "research-v2"))
    parser.add_argument("--input-dir", type=Path, default=SCRIPTS, help="Location of the two pinned historical CSVs.")
    parser.add_argument("--extension-csv", type=Path, help="Location of the pinned V2 research CSV.")
    parser.add_argument("--output-dir", type=Path, default=FORECAST_OUTPUT)
    args = parser.parse_args()
    if args.extension_csv is not None and args.provider != "research-v2":
        parser.error("--extension-csv requires --provider research-v2.")
    try:
        historical = HistoricalCSVProvider(args.input_dir)
        provider = (ResearchCSVProvider(historical, args.extension_csv or FROZEN_V2_PATH)
                    if args.provider == "research-v2" else historical)
        forecasts = DateIndependentInference().forecast_provider(provider, origin=args.origin, cutoff=args.cutoff)
        outputs = export_forecasts(forecasts, args.output_dir)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Offline inference stopped: {error}\n")
    print(f"{len(forecasts)} rows, {forecasts['scenario_id'].nunique()} scenarios, {forecasts['forecast_status'].iat[0]}")
    print(forecasts.groupby("horizon_days")["target_date"].first().to_string())
    for path in outputs:
        print(path)


if __name__ == "__main__":
    main()
