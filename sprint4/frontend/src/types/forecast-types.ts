export type ForecastScenario = {
  routeId: string
  vesselClass: string
  commodity: string
}

export type ForecastSelection = ForecastScenario & {
  originDate: string
  horizonDays: number
}

export type ForecastResult = ForecastSelection & {
  requestId: string
  idempotencyKey: string | null
  persistenceStatus: 'saved' | 'unsaved'
  persistenceError: string | null
  targetDate: string
  q10: number
  q50: number
  q90: number
  q10Raw: number
  q50Raw: number
  q90Raw: number
  rateUnit: string
  currency: string
  modelVersion: string
  modelSha256: string
  calibrationProvenance: string
  calibrationSha256: string | null
  featureContractSha256: string
  observationSource: string
  generatedAt: string
  dataClassification: string
  validationStatus: string
  latestObservationDate: string
}

export type ForecastCapabilities = {
  forecastServiceAvailable: boolean
  supportedScenarios: readonly ForecastScenario[]
  supportedHorizons: readonly number[]
  earliestObservationDate: string
  latestObservationDate: string
  modelIdentifier: string
  modelSha256: string
  calibrationSha256: string | null
  featureContractSha256: string
  dataSourceClassification: string
  observationSource: string
}

export type FreightChartPoint = {
  date: string
  observedRate?: number | null
  forecastMedian?: number | null
  forecastInterval?: [number, number] | null
}

export type HistoricalSource = 'research_csv' | 'database'

export type HistoricalObservation = {
  assessmentDate: string
  freightRate: number
  currency: string
  rateUnit: string
  sourceIdentity: string
  dataClassification: string
}

export type HistoricalSeries = {
  routeId: string
  vesselClass: string
  commodity: string
  requestedStartDate: string
  requestedEndDate: string
  availableStartDate: string
  availableEndDate: string
  observationCount: number
  observations: HistoricalObservation[]
  assessmentDate: string
  currency: string
  rateUnit: string
  source: HistoricalSource
  sourceIdentity: string[]
  dataClassification: string
  indexClassification: string
  latestAvailableObservationDate: string
  assessedAt: string
  freshness: string
}

export type HorizonPerformance = {
  horizonDays: 30 | 60
  rows: number | null
  q10Pinball: number | null
  q50Pinball: number | null
  q90Pinball: number | null
  mae: number | null
  rmse: number | null
  mape: number | null
  intervalCoverage: number | null
  intervalWidth: number | null
}

export type ForecastMetrics = {
  modelIdentifier: string
  modelSegment: 'all' | 'capesize' | 'non_capesize'
  evaluationSplit: string
  evaluationStartDate: string
  evaluationEndDate: string
  sourceArtifact: string
  dataClassification: 'synthetic'
  rateUnit: 'USD/DMT'
  metrics: readonly HorizonPerformance[]
}

export type SessionForecast = {
  sessionId: string
  forecast: ForecastResult
}

export type ForecastRunFilters = {
  routeId?: string
  vesselClass?: string
  commodity?: string
  horizonDays?: 30 | 60
  originDate?: string
  generatedFrom?: string
  generatedTo?: string
}

export type ForecastRunPage = {
  items: ForecastResult[]
  total: number
  limit: number
  offset: number
}
