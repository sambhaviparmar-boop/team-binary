import { CircleHelp, ShieldAlert } from 'lucide-react'
import type { ForecastResult } from '../../types/forecast-types'

export function ForecastInterpretation({ forecast }: { forecast: ForecastResult | null }) {
  const width = forecast ? forecast.q90 - forecast.q10 : null
  return (
    <section className="forecast-panel interpretation-panel" aria-labelledby="forecast-interpretation-title">
      <div className="forecast-panel-heading"><div><p className="forecast-eyebrow">HOW TO READ THIS OUTPUT</p><h2 id="forecast-interpretation-title">Forecast interpretation</h2></div></div>
      <div className="interpretation-grid">
        <div><CircleHelp size={16} aria-hidden="true" /><div><strong>Quantile estimates</strong><p>Q10, Q50, and Q90 are the calibrated lower, median, and upper model estimates for the single selected target date. The Q10–Q90 span is the model’s nominal central 80% prediction interval—not a guarantee for this individual forecast.</p></div></div>
        <div><ShieldAlert size={16} aria-hidden="true" /><div><strong>Uncertainty and evidence</strong><p>{forecast ? `This request’s Q10–Q90 width is ${width!.toFixed(2)} ${forecast.rateUnit}. Calibration and historical coverage are evaluated on separate synthetic research data; these outputs are not live-market or operational advice.` : 'Generate a supported forecast to see its request-specific interval width. Historical coverage is a separate test-split measure and is not live accuracy.'}</p></div></div>
      </div>
      <p className="interpretation-limit">Model explanations are limited to quantile and interval semantics. Feature-level attribution is not shown because no approved per-request attribution artifact is available.</p>
    </section>
  )
}
