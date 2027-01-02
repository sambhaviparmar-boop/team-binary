import { useState } from 'react'
import type { FormEvent } from 'react'
import type { BaselineComparison, Mode, OptimizationRequest, Recommendation, ScheduleEvidence, TransportationResult } from './optimizationApi'
import { modeLabels, runOptimization } from './optimizationApi'

const names: Record<string, string> = {
  'synthetic-haldia': 'Haldia',
  'synthetic-dhamra': 'Dhamra',
  'synthetic-paradip': 'Paradip',
  'synthetic-visakhapatnam': 'Visakhapatnam',
  'synthetic-paradip-coal': 'Paradip coal berth',
  'synthetic-haldia-coal': 'Haldia coal berth',
  'synthetic-visakhapatnam-coal': 'Visakhapatnam coal berth',
  'synthetic-handymax': 'Handymax',
  'synthetic-supramax': 'Supramax',
  'synthetic-panamax': 'Panamax',
  'synthetic-capesize': 'Capesize',
  freight: 'Freight',
  port_charge: 'Port charges',
  handling: 'Handling',
  waiting: 'Waiting',
  demurrage: 'Demurrage',
}

function label(value?: string | null) {
  return typeof value === 'string' && value ? (names[value] ?? value.replaceAll('_', ' ')) : 'Unavailable'
}

function bookingLabel(days: number) {
  return days === 0 ? 'Book now' : `Book after ${days} days`
}

function scheduleSummary(schedule: ScheduleEvidence) {
  return [
    schedule.booking_date && `Booking ${schedule.booking_date}`,
    schedule.voyage_start_date && ('Modeled voyage start ' + schedule.voyage_start_date),
    isNumber(schedule.voyage_hours) && formatNumber(schedule.voyage_hours, ' voyage hours'),
    schedule.estimated_arrival_date && ('Estimated arrival ' + schedule.estimated_arrival_date),
    schedule.berth_entry_date && ('Modeled berth entry ' + schedule.berth_entry_date),
    schedule.estimated_delivery_date && ('Estimated delivery ' + schedule.estimated_delivery_date),
    isNumber(schedule.waiting_days) && formatNumber(schedule.waiting_days, ' waiting days'),
    isNumber(schedule.demurrage_days) && formatNumber(schedule.demurrage_days, ' chargeable demurrage days'),
    schedule.normal_delivery_date && `No-wait delivery ${schedule.normal_delivery_date}`,
    schedule.latest_delivery_date && `Latest modeled delivery ${schedule.latest_delivery_date}`,
    schedule.delivery_deadline && `Deadline ${schedule.delivery_deadline}`,
  ].filter(Boolean).join(' · ')
}

const numbers = new Intl.NumberFormat('en-US', { maximumFractionDigits: 4 })

function isNumber(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value)
}

function formatNumber(value: unknown, suffix = '') {
  return isNumber(value) ? numbers.format(value) + suffix : 'Unavailable'
}

export function money(amount: number | null | undefined, currency: string | null | undefined) {
  if (!isNumber(amount) || !currency || !/^[a-z]{3}$/i.test(currency)) return 'Unavailable'
  return new Intl.NumberFormat('en-US', {
    style: 'currency', currency, currencyDisplay: 'code',
  }).format(amount)
}

export function WhatIfAnalysis({ request, original }: {
  request: OptimizationRequest
  original: Recommendation | TransportationResult
}) {
  const [quantity, setQuantity] = useState(String(request.cargo.quantity_tonnes))
  const [moisture, setMoisture] = useState(String(request.cargo.moisture_percent))
  const [running, setRunning] = useState(false)
  const [comparison, setComparison] = useState<Recommendation | TransportationResult | null>(null)
  const [messages, setMessages] = useState<readonly string[]>([])
  const stochastic = request.mode === 'stochastic'

  function clearComparison() {
    setComparison(null)
    setMessages([])
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (running) return
    clearComparison()
    const tonnes = Number(quantity)
    const percent = Number(moisture)
    if (!Number.isFinite(tonnes) || tonnes <= 0) {
      setMessages(['Enter a cargo quantity greater than zero.'])
      return
    }
    if (!moisture || !Number.isFinite(percent) || percent < 0 || percent >= 100) {
      setMessages(['Enter a moisture percentage from 0 up to, but below, 100.'])
      return
    }

    const requestId = crypto.randomUUID()
    setRunning(true)
    try {
      const outcome = await runOptimization({
        ...request,
        request_id: requestId,
        cargo: {
          ...request.cargo,
          cargo_request_id: `cargo-${requestId}`,
          quantity_tonnes: tonnes,
          moisture_percent: percent,
        },
      })
      if (outcome.type === 'result') {
        const variant = outcome.data
        if (variant.selected_plan && isNumber(variant.expected_cost)
          && ['OPTIMAL', 'FEASIBLE'].includes(variant.solver_status)) {
          setComparison(variant)
        } else {
          const status = variant.solver_status
          const message = status === 'INFEASIBLE' ? 'The what-if shipment is infeasible.'
            : status === 'INSUFFICIENT_DATA' ? 'Insufficient data to price the what-if shipment.'
              : status === 'UNSUPPORTED' ? 'The what-if shipment is outside the supported scope.'
                : 'A priced plan is unavailable for the what-if shipment.'
          const reasons = variant.rejected_candidates
            .filter(candidate => !candidate.candidate_id?.startsWith('other-schedule-'))
            .flatMap(candidate => candidate.reasons ?? [])
          setMessages([message, ...new Set(reasons.length ? reasons : variant.warnings)])
        }
      } else if (outcome.type === 'input-error') {
        setMessages(outcome.messages)
      } else {
        setMessages([outcome.type === 'server-error' ? outcome.message : 'Could not reach the backend. Try again.'])
      }
    } finally {
      setRunning(false)
    }
  }

  const costsMatch = original.currency === 'USD' && comparison?.currency === 'USD'
  const difference = costsMatch && isNumber(original.expected_cost) && isNumber(comparison?.expected_cost)
    ? comparison.expected_cost - original.expected_cost : null
  const differencePercent = difference !== null && original.expected_cost
    ? `${(100 * difference / original.expected_cost).toFixed(2)}%` : 'Unavailable'
  const plans = [original.selected_plan, comparison?.selected_plan]

  return <section className="card" aria-labelledby="what-if-heading">
    <h2 id="what-if-heading">What-if Analysis</h2>
    <form onSubmit={submit} onChange={clearComparison} noValidate>
      <fieldset disabled={running}>
        <div className="form-grid">
          <label>What-if cargo quantity ({request.cargo.weight_basis})
            <input type="number" step="any" value={quantity} onChange={event => setQuantity(event.target.value)} />
          </label>
          <label>What-if moisture (%)
            <input type="number" step="any" value={moisture} onChange={event => setMoisture(event.target.value)} />
          </label>
        </div>
        <div className="form-actions">
          <button className="primary" type="submit">{running ? 'Running what-if…' : 'Run What-if'}</button>
          <button type="button" onClick={() => {
            setQuantity(String(request.cargo.quantity_tonnes))
            setMoisture(String(request.cargo.moisture_percent))
            clearComparison()
          }}>Reset</button>
        </div>
      </fieldset>
    </form>
    {messages.length > 0 && <div className="form-error mt-2" role="alert">
      <ul>{messages.map(message => <li key={message}>{message}</li>)}</ul>
    </div>}
    {comparison && <div className="table-scroll mt-3" tabIndex={0} aria-label="Scrollable what-if comparison">
      <table aria-label="Original versus what-if">
        <thead><tr><th scope="col">Result</th><th scope="col">Original</th><th scope="col">What-if</th></tr></thead>
        <tbody>
          <tr><th scope="row">Selected vessel</th>{plans.map((plan, index) => <td key={index}>
            {plan && 'transfer' in plan && plan.transfer
              ? `${plan.transfer.mother_vessel} and ${plan.transfer.connecting_vessel}`
              : plan ? label('vessel' in plan ? plan.vessel : plan.vessel_class) : 'Unavailable'}
            {plan && <small>{' · '}{stochastic && 'booking_offset' in plan && isNumber(plan.booking_offset)
              ? bookingLabel(plan.booking_offset) : label(plan.transportation_mode)}</small>}
          </td>)}</tr>
          <tr><th scope="row">{stochastic ? 'Total expected cost' : 'Total cost'}</th>
            <td>{money(original.expected_cost, original.currency)}</td>
            <td>{money(comparison.expected_cost, comparison.currency)}</td>
          </tr>
        </tbody>
      </table>
      <p className="mt-2" role="status"><strong>Cost difference</strong>{' (what-if minus original) '}
        {money(difference, 'USD')} ({differencePercent})
      </p>
    </div>}
  </section>
}

function BookingComparison({ result }: { result: Recommendation }) {
  const comparison = result.booking_comparison
  const immediate = comparison?.immediate_cost
  const optimized = comparison?.optimized_cost
  const savings = comparison?.savings
  const percent = comparison?.savings_percent
  const comparable = isNumber(immediate) && isNumber(optimized) && isNumber(savings)
    && typeof result.currency === 'string' && /^[a-z]{3}$/i.test(result.currency)
  const scale = comparable ? Math.max(immediate, optimized) : 0
  const reason = comparison?.reason ?? 'A comparable cost for immediate booking is unavailable.'

  return <section className="card" aria-labelledby="booking-comparison-heading">
    <h2 id="booking-comparison-heading">Immediate vs optimized booking</h2>
    {comparable ? <>
      <p className="muted">Expected costs under the same shipment and scenario assumptions.</p>
      <ul className="cost-bars" aria-label="Expected booking costs on a shared zero-based scale">
        {[
          { label: 'Immediate booking · ' + (comparison?.immediate_vessel ?? 'Vessel unavailable'), cost: immediate },
          { label: 'Optimized · ' + (comparison?.optimized_vessel ?? 'Vessel unavailable')
            + ' · ' + (comparison?.optimized_booking_date ?? 'Date unavailable'), cost: optimized },
        ].map((bar, index) => <li key={bar.label}>
          <div className="section-top"><span>{bar.label}</span><strong>{money(bar.cost, result.currency)}</strong></div>
          <div className="cost-bar-track" aria-hidden="true">
            <div className={index ? 'cost-bar optimized' : 'cost-bar'} style={{ width: `${scale ? 100 * bar.cost / scale : 0}%` }} />
          </div>
        </li>)}
      </ul>
      <p><strong>Expected savings {money(savings, result.currency)}{isNumber(percent) && ` (${percent.toFixed(2)}%)`}</strong></p>
      {!isNumber(percent) && <small>Percentage unavailable because the immediate cost is zero.</small>}
    </> : <p className="muted">Comparison unavailable. {reason}</p>}
  </section>
}

export default function OptimizationResults({ result, mode, commodity }: {
  result: Recommendation; mode: Mode; commodity?: string
}) {
  const plan = result.selected_plan
  const oracle = result.oracle_verification
  const stochastic = mode === 'stochastic'
  const forecasts = result.forecast_distributions ?? []
  const hasPricedForecast = forecasts.some(forecast => forecast.used_for_pricing)
  const scenarios = result.scenario_costs ?? []
  const costLabel = stochastic ? 'Total expected cost'
    : 'Total cost'
  const missingData = result.warnings.find(warning => warning.startsWith('Missing required data fields: '))
  const statusMessage = result.solver_status === 'INFEASIBLE'
    ? 'No feasible plan among the evaluated candidates.'
    : result.solver_status === 'INSUFFICIENT_DATA'
      ? missingData ?? 'Insufficient data to recommend a plan for this request.'
      : 'The backend returned no selected plan.'

  return (
    <>
      <section className="card" aria-labelledby="plan-heading">
        <div className="section-top">
          <h2 id="plan-heading">Recommended delivery plan</h2>
          <span className={plan ? 'badge success' : 'badge caution'}>{label(result.solver_status)}</span>
        </div>
        <p className="muted">{modeLabels[mode]}</p>
        {result.warnings.filter(warning => warning.startsWith('Incomplete comparison.') || warning.startsWith('Synthetic Haldia tide assumption:')
          || warning.startsWith('The Haldia tide and fixed')).map(warning =>
          <p className="notice mt-2" key={warning}>{warning}</p>,
        )}
        {result.warnings.filter(warning => warning.startsWith('Direct schedules use')).map(warning =>
          <details key={warning}><summary>Modeled schedule assumptions</summary><p>{warning}</p></details>,
        )}
        {plan ? (
          <>
            <p className="muted">{mode === 'stochastic' ? 'Lowest expected cost among the evaluated booking options.' : 'Cheapest feasible option among the evaluated candidates.'}</p>
            <div className="plan-summary">
              <div><span>Selected vessel</span><strong>{label(plan.vessel_id)}</strong></div>
              <div><span>{costLabel}</span><strong>{money(result.expected_cost, result.currency)}</strong></div>
            </div>
            <dl className="details-grid">
              <div><dt>Vessel class</dt><dd>{plan.vessel_class}</dd></div>
              {plan.origin_port_id && <div><dt>Evaluated origin</dt><dd>{label(plan.origin_port_id)}</dd></div>}
              <div><dt>Destination port</dt><dd>{label(plan.port_id)}</dd></div>
              <div><dt>Selected berth</dt><dd>{label(plan.berth_id)}</dd></div>
              <div><dt>Transportation mode</dt><dd className="capitalize">{plan.transportation_mode}</dd></div>
              {commodity && <div><dt>Commodity</dt><dd>{commodity}</dd></div>}
              <div><dt>Cargo</dt><dd>{formatNumber(plan.cargo_quantity_tonnes)} {plan.cargo_basis}</dd></div>
              <div><dt>Currency</dt><dd>{result.currency}</dd></div>
              {stochastic && isNumber(plan.booking_offset) && <div><dt>Booking decision</dt><dd>{bookingLabel(plan.booking_offset)}{plan.schedule?.booking_date && (' · ' + plan.schedule.booking_date)}</dd></div>}
              {plan.route_id && <div><dt>Booking route</dt><dd>{plan.route_id}</dd></div>}
            </dl>
          </>
        ) : <p className="notice" role="status">{statusMessage}</p>}
        <p className="verification">{oracle?.verified ? 'Optimization Verified' : 'Independent verification'} <strong>{oracle ? (oracle.verified ? 'Passed' : 'Failed') : 'Unavailable'}</strong></p>
      </section>

      {stochastic && <BookingComparison result={result} />}

      {forecasts.length > 0 && <section className="card" aria-labelledby="freight-forecast-heading">
        <h2 id="freight-forecast-heading">Freight forecast</h2>
        <p className="muted">
          {hasPricedForecast
            ? 'The selected future booking options use these forecasts in the scenario costs.'
            : 'Frozen forecast evidence only. No booking cost was calculated for this request.'}
        </p>
        <div className="table-scroll" tabIndex={0} aria-label="Scrollable freight forecast">
          <table>
            <thead><tr>
              <th scope="col">Candidate</th><th scope="col">Horizon</th>
              <th scope="col">Q10</th><th scope="col">Q50</th><th scope="col">Q90</th>
            </tr></thead>
            <tbody>{forecasts.map(forecast => {
              const selected = Boolean(plan && plan.vessel_class === forecast.vessel_class && plan.booking_offset === forecast.horizon_days)
              return <tr key={`${forecast.route_id}-${forecast.vessel_class}-${forecast.horizon_days}`}>
                <th scope="row">{forecast.vessel_class}{selected && ' · Selected'}<br /><small>{forecast.route_id}</small></th>
                <td>{formatNumber(forecast.horizon_days, ' days')}<br /><small>Target {forecast.target_date ?? 'Unavailable'}</small></td>
                <td>{formatNumber(forecast.q10_calibrated)}</td>
                <td>{formatNumber(forecast.q50)}</td>
                <td>{formatNumber(forecast.q90_calibrated)}</td>
              </tr>
            })}</tbody>
          </table>
        </div>
        <p className="muted mt-2">Historical origin {forecasts[0].assessment_date} · {forecasts[0].rate_unit} · Q10 and Q90 are calibrated freight estimates.</p>
        <p className="muted mt-2">The model uses synthetic freight observations from the restored PostgreSQL database.</p>
      </section>}

      {result.cost_breakdown.length > 0 && (
        <section className="card">
          <h2>Cost breakdown</h2>
          <div className="table-scroll" tabIndex={0} aria-label="Scrollable cost breakdown">
            <table>
              <thead><tr><th scope="col">Component</th><th scope="col">Basis</th><th scope="col">Amount</th></tr></thead>
              <tbody>{result.cost_breakdown.filter(line => line.cost_code !== 'expected_total').map(line => (
                <tr key={line.cost_code}>
                  <th scope="row">{label(line.cost_code?.replace(/^expected_/, ''))}</th>
                  <td>{isNumber(line.quantity) && isNumber(line.unit_rate)
                    ? `${numbers.format(line.quantity)} ${line.quantity_unit} × ${numbers.format(line.unit_rate)} ${line.rate_unit}`
                    : 'Scenario-weighted'}</td>
                  <td>{money(line.amount, line.currency)}</td>
                </tr>
              ))}</tbody>
              <tfoot><tr><th scope="row" colSpan={2}>{costLabel}</th><td>{money(result.expected_cost, result.currency)}</td></tr></tfoot>
            </table>
          </div>
        </section>
      )}

      {(result.risk_metrics || scenarios.length > 0) && (
        <section className="card">
          <h2>Booking risk</h2>
          <p className="muted">Expected cost is the probability-weighted average. The minimum and maximum are the lowest and highest modeled costs. Standard deviation measures how much scenario costs vary.</p>
          <dl className="details-grid">
            <div><dt>Expected cost</dt><dd>{money(result.risk_metrics?.expected_cost ?? result.expected_cost, result.currency)}</dd></div>
            <div><dt>Minimum scenario cost</dt><dd>{money(result.risk_metrics?.minimum_scenario_cost, result.currency)}</dd></div>
            <div><dt>Maximum scenario cost</dt><dd>{money(result.risk_metrics?.maximum_scenario_cost, result.currency)}</dd></div>
            <div><dt>Cost standard deviation</dt><dd>{money(result.risk_metrics?.probability_weighted_standard_deviation, result.currency)}</dd></div>
          </dl>
          {scenarios.length > 0 && <details>
            <summary>Scenario costs and probabilities</summary>
            <p className="muted">Synthetic assumptions. The table includes modeled cases with zero probability.</p>
            <div className="table-scroll" tabIndex={0} aria-label="Scrollable scenario costs">
              <table>
                <thead><tr>
                  <th scope="col">Freight case</th><th scope="col">Congestion</th><th scope="col">Chance</th>
                  <th scope="col">Freight</th><th scope="col">Waiting</th><th scope="col">Demurrage</th>
                  <th scope="col">Total</th>
                </tr></thead>
                <tbody>{scenarios.map((row, index) => <tr key={row.scenario_id ?? index}>
                  <th scope="row">{typeof row.freight_case === 'string' && row.freight_case
                    ? row.freight_case.toUpperCase() : 'Unavailable'}</th>
                  <td>{row.congestion_case || 'Unavailable'}{isNumber(row.waiting_days) && ` · ${formatNumber(row.waiting_days, ' d')}`}</td>
                  <td>{isNumber(row.probability_weight) ? formatNumber(100 * row.probability_weight, '%') : 'Unavailable'}</td>
                  <td>{money(row.freight_cost, result.currency)}</td>
                  <td>{money(row.congestion_waiting_cost, result.currency)}</td>
                  <td>{money(row.demurrage_cost, result.currency)}</td>
                  <td>{money(row.total_cost, result.currency)}</td>
                </tr>)}</tbody>
              </table>
            </div>
          </details>}
        </section>
      )}

      <section className="card">
        <h2>{mode === 'stochastic' ? 'Booking alternatives' : 'Transportation alternatives'}</h2>
        {!stochastic && <p className="muted">Direct delivery candidates for this shipment.</p>}
        {plan && <div className="comparison-line candidate-selected">
          <div>
            <strong>{stochastic && isNumber(plan.booking_offset) ? plan.vessel_class + ' · ' + bookingLabel(plan.booking_offset) : label(plan.vessel_id)}</strong>
            <p>{money(result.expected_cost, result.currency)}</p>
            {plan.schedule && <p className="muted">
              <strong>Schedule feasible</strong> · {scheduleSummary(plan.schedule)}

            </p>}
          </div>
          <span className="badge success">{mode === 'stochastic' ? 'Selected' : 'Recommended'}</span>
        </div>}
        {result.alternatives.map(option => (
          <div className="comparison-line" key={option.candidate_id}>
            <div>
              <strong>{stochastic && isNumber(option.booking_offset) ? (option.vessel ?? 'Vessel unavailable') + ' · ' + bookingLabel(option.booking_offset) : option.vessel ?? option.candidate_id}</strong>
              <p className="muted">{option.port && `${label(option.port)} · ${label(option.berth)} · `}{money(option.objective_cost, result.currency)}</p>
              {option.schedule && <p className="muted">{scheduleSummary(option.schedule)}</p>}
            </div>
            <span className="badge success">{mode === 'stochastic' && option.candidate_id === result.runner_up?.candidate_id ? 'Feasible · Runner-up' : 'Feasible alternative'}</span>
          </div>
        ))}
        {result.rejected_candidates.map(option => {
          const infeasible = option.rejection_classification === 'INFEASIBLE'
          return (
            <div className="comparison-line" key={option.candidate_id}>
              <div>
                <strong>{stochastic && isNumber(option.booking_offset) ? (option.vessel ?? 'Vessel unavailable') + ' · ' + bookingLabel(option.booking_offset) : option.vessel ?? option.candidate_id}</strong>
                {option.schedule && <p className="muted">{scheduleSummary(option.schedule)}</p>}
                {[...new Set(option.reasons ?? [])].map(reason => <p className="muted" key={reason}>{reason}</p>)}
              </div>
              <span className={infeasible ? 'badge caution' : 'badge'}>{option.rejection_type === 'schedule' ? 'Schedule infeasible' : option.rejection_type === 'physical' ? 'Physically infeasible'
                : infeasible ? 'Infeasible' : option.rejection_classification === 'INSUFFICIENT_DATA' ? 'Missing data' : 'Unavailable'}</span>
            </div>
          )
        })}
        {!plan && result.rejected_candidates.length === 0 && <p className="muted">Candidate comparisons are unavailable for this request.</p>}
        {result.constraint_explanations.length > 0 ? (
          <details>
            <summary>Constraint explanations ({result.constraint_explanations.length})</summary>
            <ul className="evidence-list">{result.constraint_explanations.map((item, index) => (
              <li key={`${item.constraint_id}-${index}`}>
                <strong>{label(item.name)}</strong> · {label(item.status)}
                {item.actual_value !== null && <p>Actual {item.actual_value} {item.unit} · Limit {item.allowed_value ?? 'Unavailable'} {item.unit}</p>}
              </li>
            ))}</ul>
          </details>
        ) : <p className="muted">{result.rejected_candidates.length ? 'See candidate reasons above for available constraint evidence.' : 'Constraint evidence is unavailable.'}</p>}
      </section>

    </>
  )
}


export function Baselines({ rows }: { rows: BaselineComparison[] }) {
  const comparable = rows.filter((row): row is BaselineComparison & { baseline_cost: number; optimized_cost: number } =>
    isNumber(row.baseline_cost) && isNumber(row.optimized_cost),
  )
  const optimized = comparable[0]
  const bars = [
    ...comparable.map(row => ({
      name: row.policy === 'B0_naive_spot' ? 'B0 baseline' : 'B1 baseline',
      cost: row.baseline_cost,
      currency: row.currency,
      vessel: row.vessel,
      optimized: false,
    })),
    ...(optimized ? [{
      name: 'Optimized cost',
      cost: optimized.optimized_cost, currency: optimized.currency, vessel: null, optimized: true,
    }] : []),
  ]
  const scale = Math.max(0, ...bars.map(bar => bar.cost))
  const unavailable = rows.filter(row => !isNumber(row.baseline_cost) || !isNumber(row.optimized_cost))

  return <section className="card" aria-labelledby="baseline-heading">
    <h2 id="baseline-heading">Baseline comparison and savings</h2>
    {bars.length > 0 ? <>
      <ul className="cost-bars" aria-label="Costs on a shared zero-based scale">
        {bars.map(bar => <li key={bar.name}>
          <div className="section-top"><span>{bar.name}</span><strong>{money(bar.cost, bar.currency)}</strong></div>
          {bar.vessel && <small>{bar.vessel}</small>}
          <div className="cost-bar-track" aria-hidden="true">
            <div className={bar.optimized ? 'cost-bar optimized' : 'cost-bar'}
              style={{ width: `${scale ? bar.cost / scale * 100 : 0}%` }} />
          </div>
        </li>)}
      </ul>
      <ul className="savings-list" aria-label="Savings by baseline">
        {comparable.map(row => <li key={row.policy}>
          <span>{row.policy === 'B0_naive_spot' ? 'vs B0' : 'vs B1'}</span>
          {!isNumber(row.savings) || !isNumber(row.savings_percent)
            ? <span className="muted">{row.reason ?? 'Savings unavailable.'}</span>
            : <strong>{row.savings < 0 ? 'Cost increase' : 'Savings'} {money(Math.abs(row.savings), row.currency)} ({Math.abs(row.savings_percent).toFixed(2)}%)</strong>}
        </li>)}
      </ul>
    </> : <p className="muted">No comparable baseline is available.</p>}
    {unavailable.map(row => <p className="muted mt-2" key={row.policy}>
      <strong>{row.policy === 'B0_naive_spot' ? 'B0 unavailable' : 'B1 unavailable'}.</strong>{' '}
      {row.reason?.replace(/^Savings unavailable:\s*/i, '')}
    </p>)}
  </section>
}

