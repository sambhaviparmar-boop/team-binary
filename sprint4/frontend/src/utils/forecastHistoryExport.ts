import { downloadCsv } from './csvExport'
import type { ForecastResult } from '../types/forecast-types'

export function exportForecastRecords(records: readonly ForecastResult[], kind: 'filtered' | 'complete') {
  if (!records.length) return
  downloadCsv(`FreightIQ_Saved_Forecasts_${kind}_${new Date().toISOString().slice(0, 10)}.csv`, [
    'forecast_id', 'generated_at_utc', 'route_id', 'vessel_class', 'commodity', 'forecast_origin', 'forecast_target', 'horizon_days',
    'raw_q10', 'raw_q50', 'raw_q90', 'calibrated_q10', 'calibrated_q50', 'calibrated_q90', 'rate_unit',
    'model_identity', 'model_sha256', 'calibration_identity', 'calibration_sha256', 'feature_cutoff_date', 'data_source', 'data_classification',
  ], records.map((item) => [item.requestId, item.generatedAt, item.routeId, item.vesselClass, item.commodity, item.originDate,
    item.targetDate, item.horizonDays, item.q10Raw, item.q50Raw, item.q90Raw, item.q10, item.q50, item.q90, item.rateUnit,
    item.modelVersion, item.modelSha256, item.calibrationProvenance, item.calibrationSha256, item.latestObservationDate,
    item.observationSource, item.dataClassification]))
}
