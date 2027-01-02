import { money } from './OptimizationResults'
import type { Recommendation, TideEvidence, TransportationPlan, TransportationResult } from './optimizationApi'

const rejectionLabels: Record<string, string> = {
  missing_data: 'Insufficient data',
  physical: 'Physically infeasible',
  schedule: 'Schedule infeasible',
  transfer_capacity: 'Insufficient transfer capacity',
  service_unavailable: 'Service unavailable',
}
const numbers = new Intl.NumberFormat('en-US', { maximumFractionDigits: 3 })

function Charges({ lines }: { lines: Recommendation['cost_breakdown'] }) {
  if (!lines.length) return <p className="muted">Charges unavailable.</p>
  return <div className="table-scroll" tabIndex={0} aria-label="Scrollable charges">
    <table>
      <thead><tr><th scope="col">Charge</th><th scope="col">Amount</th></tr></thead>
      <tbody>{lines.map((line, index) => (
        <tr key={index}>
          <th scope="row">{line.cost_code.replaceAll('_', ' ')} {line.scope_id && <small>· {line.scope_id}</small>}</th>
          <td>{money(line.amount, line.currency)}</td>
        </tr>
      ))}</tbody>
    </table>
  </div>
}

function TideChecks({ checks }: { checks: TideEvidence[] }) {
  if (!checks.length) return null
  return <div>
    <h3>Tide and waiting details</h3>
    {checks.map(check => <div className="mt-2" key={check.vessel + check.window_id}>
      <strong>{check.vessel} · {check.status.replaceAll('_', ' ')}</strong>
      <p>Window {check.window_start} to {check.window_end}</p>
      <p>Arrival {check.arrival_at} · Draft limit {check.draft_limit_m === null ? 'Unavailable' : check.draft_limit_m + ' m'}</p>
      <p>Entry {check.entry_at ?? 'Unavailable'} · Waiting {check.waiting_hours === null ? 'Unavailable' : numbers.format(check.waiting_hours) + ' h'}</p>
      {check.reasons.map(reason => <p className="muted" key={reason}>{reason}</p>)}
      {check.cost_breakdown.length > 0 && <Charges lines={check.cost_breakdown} />}
    </div>)}
  </div>
}

function PlanDetails({ plan }: { plan: TransportationPlan }) {
  const transfer = plan.transfer
  return <>
    <p>Final port {plan.port} · Berth {plan.berth ?? 'Unavailable'}</p>
    {transfer && <>
      <h3>{transfer.intermediate_port ? 'Transshipment details' : 'Lighterage details'}</h3>
      {transfer.intermediate_port && <p>Transfer port {transfer.intermediate_port}</p>}
      <p>Transferred {numbers.format(transfer.quantity)} {transfer.basis} · Duration {numbers.format(transfer.hours)} h</p>
      <p>Service capacity {numbers.format(transfer.service_capacity_wmt)} WMT · Throughput {numbers.format(transfer.throughput_wmt_per_day)} WMT/day</p>
      {transfer.retained_wmt !== undefined && <p>Retained {numbers.format(transfer.retained_wmt)} WMT · Post-transfer draft {transfer.post_transfer_draft_m} m</p>}
      {transfer.storage_hours !== undefined && <p>Storage {transfer.storage_hours} h</p>}
      {transfer.transfer_start_at && <p>Transfer starts {transfer.transfer_start_at}</p>}
      {transfer.transfer_complete_at && <p>Transfer completes {transfer.transfer_complete_at}</p>}
      {transfer.connecting_departure_at && <p>Applicable departure {transfer.connecting_departure_at}</p>}
    </>}
    <h3>Shipping legs</h3>
    <ul className="evidence-list">{plan.legs.map(leg => (
      <li key={leg.id}>{leg.origin} → {leg.destination} · {leg.vessel} · {numbers.format(leg.quantity)} {leg.basis}<br />
        Departure {leg.departure_at} · Arrival {leg.arrival_at}
      </li>
    ))}</ul>
    <h3>Cost breakdown</h3>
    <Charges lines={plan.cost_breakdown} />
    <TideChecks checks={plan.tide_checks} />
  </>
}

export default function TransportationResults({ result }: { result: TransportationResult }) {
  const selected = result.selected_plan
  const feasible = selected ? [selected, ...result.alternatives] : result.alternatives
  const otherSchedules = result.rejected_candidates.filter(plan => plan.candidate_id.startsWith('other-schedule-'))
  const rejected = result.rejected_candidates.filter(plan => !plan.candidate_id.startsWith('other-schedule-'))

  return (
    <section className="card" aria-labelledby="transportation-heading">
      <h2 id="transportation-heading">Transportation alternatives</h2>
      <div role="region" aria-label="Transportation result">
        {!selected && <p className="notice">No complete transportation recommendation is available for this request.</p>}
        <div className="transport-options">
          {feasible.map(plan => {
            const recommended = plan === selected
            const transfer = plan.transfer
            return <article className={recommended ? 'transport-option candidate-selected' : 'transport-option'} key={plan.candidate_id}>
              <div className="section-top">
                <h3 className="capitalize">{plan.transportation_mode}</h3>
                <span className={recommended ? 'badge success' : 'badge'}>{recommended ? 'Recommended' : 'Feasible alternative'}</span>
              </div>
              <dl className="details-grid">
                <div><dt>Vessels</dt><dd>{transfer ? `${transfer.mother_vessel} and ${transfer.connecting_vessel}` : plan.vessel}</dd></div>
                <div><dt>Total cost</dt><dd>{money(recommended ? result.expected_cost : plan.objective_cost, result.currency)}</dd></div>
                {plan.schedule && <div><dt>Authored delivery</dt><dd>{plan.schedule.latest_delivery_date}</dd></div>}
                {plan.schedule?.delivery_deadline && <div><dt>Deadline</dt><dd>{plan.schedule.delivery_deadline} · Feasible</dd></div>}
              </dl>
              <details>
                <summary>Shipment details</summary>
                <PlanDetails plan={plan} />
              </details>
            </article>
          })}
          {rejected.map(plan => <article className="transport-option" key={plan.candidate_id}>
            <div className="section-top">
              <h3 className="capitalize">{plan.transportation_mode ?? 'Candidate'}</h3>
              <span className="badge caution">{rejectionLabels[plan.rejection_type ?? ''] ?? 'Unavailable'}</span>
            </div>
            <dl className="details-grid">
              <div><dt>Vessels</dt><dd>{plan.vessel}</dd></div>
              <div><dt>Total cost</dt><dd>Unavailable</dd></div>
            </dl>
            <ul className="evidence-list mt-2">{[...new Set(plan.reasons)].map(reason => <li key={reason}>{reason}</li>)}</ul>
            {!!plan.tide_checks?.length && <details>
              <summary>Tide and draft details</summary>
              <TideChecks checks={plan.tide_checks} />
            </details>}
          </article>)}
        </div>
        {otherSchedules.length > 0 && <p className="muted mt-3">
          A different shipment schedule excludes {otherSchedules.map(plan => plan.transportation_mode).join(', ')} from this comparison.
        </p>}
        {result.oracle_verification?.verified && <p className="verification"><strong>Optimization Verified</strong></p>}
      </div>
    </section>
  )
}

