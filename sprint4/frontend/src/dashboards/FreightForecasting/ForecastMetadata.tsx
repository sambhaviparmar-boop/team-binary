import { CALIBRATION_PERIOD, CALIBRATION_SHA256, FROZEN_MODEL_SHA256, FROZEN_MODEL_VERSION, LAST_OBSERVATION_DATE } from './forecast-reference'
import type { ForecastCapabilities, ForecastResult, ForecastSelection } from '../../types/forecast-types'

type Props = { selection: ForecastSelection; forecast: ForecastResult | null; capabilities?: ForecastCapabilities; matchesSelection: boolean }

export function ForecastMetadata({ selection, forecast, capabilities, matchesSelection }: Props) {
  const fields = [
    ['Model version', forecast?.modelVersion ?? capabilities?.modelIdentifier ?? FROZEN_MODEL_VERSION],
    ['Forecast origin', forecast?.originDate ?? `${selection.originDate} · selected, not generated`],
    ['Generated timestamp', forecast?.generatedAt ?? null],
    ['Forecast target date', forecast?.targetDate ?? null],
    ['Forecast request ID', forecast?.requestId ?? null],
    ['Shipping route', forecast?.routeId ?? selection.routeId],
    ['Vessel class', forecast?.vesselClass ?? selection.vesselClass],
    ['Commodity', forecast?.commodity ?? selection.commodity.replaceAll('_', ' ')],
    ['Forecast horizon', forecast ? `${forecast.horizonDays} days` : `${selection.horizonDays} days · selected`],
    ['Currency / rate unit', forecast ? `${forecast.currency} / ${forecast.rateUnit}` : 'USD / USD/DMT · contract unit'],
    ['Data source classification', forecast?.dataClassification ?? capabilities?.dataSourceClassification ?? 'Synthetic · checksummed research CSV'],
    ['Observation source', forecast?.observationSource ?? capabilities?.observationSource ?? 'Not available'],
    ['Calibration provenance', forecast?.calibrationProvenance ?? null],
    ['Calibration period', forecast ? 'Frozen calibrated quantiles' : CALIBRATION_PERIOD],
    ['Last applicable observation date', forecast?.latestObservationDate ?? capabilities?.latestObservationDate ?? LAST_OBSERVATION_DATE],
    ['Frozen model SHA-256', forecast?.modelSha256 ?? capabilities?.modelSha256 ?? FROZEN_MODEL_SHA256],
    ['Calibration SHA-256', forecast?.calibrationSha256 ?? capabilities?.calibrationSha256 ?? CALIBRATION_SHA256],
    ['Feature contract SHA-256', forecast?.featureContractSha256 ?? capabilities?.featureContractSha256 ?? null],
    ['Validation status', forecast?.validationStatus ?? null],
  ] as const

  return (
    <section className="forecast-panel metadata-panel" aria-labelledby="forecast-metadata-title">
      <div className="forecast-panel-heading"><div><p className="forecast-eyebrow">SOURCE & MODEL CONTEXT</p><h2 id="forecast-metadata-title">Forecast metadata</h2></div></div>
      <dl className="metadata-grid">
        {fields.map(([label, value]) => <div key={label} className={label.includes('SHA-256') ? 'metadata-hash' : undefined}><dt>{label}</dt><dd>{value ?? 'Not available'}</dd></div>)}
      </dl>
      <p className="metadata-note">{forecast
        ? matchesSelection ? 'Metadata describes the forecast response for the current controls.' : 'Metadata describes the prior forecast response; current form controls are different.'
        : 'Selected controls are request context only; no forecast response has been generated.'}</p>
    </section>
  )
}
