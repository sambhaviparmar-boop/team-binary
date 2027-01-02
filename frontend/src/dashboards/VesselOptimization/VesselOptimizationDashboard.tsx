import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import TransportationResults from './TransportationExamples'
import TransportationMap from './TransportationMap'
import OptimizationResults, { Baselines, WhatIfAnalysis } from './OptimizationResults'
import { checkBackend, loadCatalog, modeLabels, runOptimization } from './optimizationApi'
import type { BookingOffset, Catalog, Commodity, Mode, OptimizationRequest, Recommendation, TransportationResult, WeightBasis } from './optimizationApi'
import { findMapPort, hayPoint } from './portLocations'

const vesselNames: Record<string, string> = {
  'synthetic-supramax': 'Supramax',
  'synthetic-panamax': 'Panamax',
  'synthetic-capesize': 'Capesize',
  'synthetic-handymax': 'Handymax',
}
const bookingOptions = [
  { days: 0, label: 'Book now' },
  { days: 30, label: 'Book after 30 days' },
  { days: 60, label: 'Book after 60 days' },
] as const
const defaultForm = {
  mode: 'deterministic' as Mode,
  portId: 'synthetic-paradip',
  transportationContext: '',
  commodity: 'coking_coal' as Commodity,
  quantity: '10000',
  basis: 'WMT' as WeightBasis,
  moisture: '8',
  date: '2026-12-05',
  vesselIds: ['synthetic-supramax', 'synthetic-panamax', 'synthetic-capesize'],
  bookingOffsets: [0, 30, 60] as BookingOffset[],
  deliveryDate: '',
  useSyntheticHaldiaTides: false,
}

export default function VesselOptimizationDashboard() {
  const [form, setForm] = useState(defaultForm)
  const [catalog, setCatalog] = useState<Catalog | null>(null)
  const port = catalog?.ports.find(option => option.id === form.portId)
  const booking = catalog?.booking_fixture
  const bookingMode = form.mode === 'stochastic'
  const transportation = form.mode === 'transportation'
  const forecastScenarios = catalog?.forecast_scenarios ?? []
  const destinations = catalog?.ports.filter(option => option.destination_available) ?? []
  const haldia = form.portId === 'synthetic-haldia'
  const haldiaBooking = bookingMode && haldia && form.commodity === 'thermal_coal'
  const tideOptInAllowed = haldiaBooking && form.date === booking?.as_of
  const hasTransportationContext = transportation && haldia && form.commodity === 'coking_coal'
  const context = hasTransportationContext ? form.transportationContext : ''
  const contexts = catalog?.transportation_examples ?? []
  const selectedContext = contexts.find(option => option.id === context)
  const availableVesselIds = bookingMode ? Object.keys(vesselNames)
    : selectedContext?.vessel_ids ?? port?.candidate_vessel_ids ?? defaultForm.vesselIds
  const selectedVessels = form.vesselIds.filter(id => availableVesselIds.includes(id))
  const showForecastCoverage = bookingMode && forecastScenarios.length > 0 && form.bookingOffsets.some(days => days > 0)
  const commodities = catalog?.commodities
    ?? [{ id: 'coking_coal', name: 'Coking coal' }, { id: 'thermal_coal', name: 'Thermal coal' }]
  const berth = port?.berths[0]
  const berthId = berth?.id
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<{ title: string; messages: readonly string[] } | null>(null)
  const [original, setOriginal] = useState<{
    request: OptimizationRequest
    result: Recommendation | TransportationResult
  } | null>(null)
  const result = original?.result ?? null
  const plan = result?.selected_plan
  const origin = findMapPort(plan && 'legs' in plan ? plan.legs[0]?.origin : plan?.origin_port_id)
  const coastalDirect = form.mode === 'deterministic' && haldia
  const missingData = result && !result.selected_plan ? result.warnings.filter(warning =>
    !/^(Synthetic development|Synthetic physical checks only|Dhamra's later Haldia schedule|Not directly comparable)/.test(warning),
  ) : []

  useEffect(() => {
    async function loadPlanningCatalog() {
      if (await checkBackend()) setCatalog(await loadCatalog())
    }
    void loadPlanningCatalog()
  }, [])

  function clearResult() {
    setError(null)
    setOriginal(null)
  }

  function loadBookingExample() {
    if (!booking) return
    setForm({
      ...defaultForm, mode: 'stochastic', portId: booking.port_id,
      commodity: booking.commodity, vesselIds: [booking.vessel_id],
      quantity: String(booking.quantity_tonnes), moisture: String(booking.moisture_percent), date: booking.as_of,
    })
    clearResult()
  }

  function changePort(portId: string) {
    const nextPort = catalog?.ports.find(option => option.id === portId)
    if (!nextPort) return
    setForm({
      ...form, portId, transportationContext: '', useSyntheticHaldiaTides: false,
      vesselIds: bookingMode ? form.vesselIds : form.vesselIds.filter(id => nextPort.candidate_vessel_ids.includes(id)),
    })
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (loading) return
    clearResult()

    const quantity = Number(form.quantity)
    const moisture = Number(form.moisture)
    const date = form.date
    const vesselIds = selectedVessels
    const messages: string[] = []
    if (!Number.isFinite(quantity) || quantity <= 0) {
      messages.push('Enter a cargo quantity greater than zero.')
    }
    if (!form.moisture || !Number.isFinite(moisture) || moisture < 0 || moisture >= 100) {
      messages.push('Enter a moisture percentage from 0 up to, but below, 100.')
    }
    if (!berthId) messages.push('The synthetic berth for this destination is unavailable.')
    if (!date) messages.push('Enter an assessment date.')
    if (!form.deliveryDate) messages.push('Enter a delivery date.')
    else if (date && form.deliveryDate < date) messages.push('Delivery date must be on or after the assessment date.')
    if (vesselIds.length === 0) messages.push('Select at least one vessel candidate.')
    if (bookingMode && !form.bookingOffsets.length) messages.push('Select at least one booking option.')
    if (messages.length || !berthId) {
      setError({ title: 'Check your inputs', messages })
      return
    }

    setLoading(true)
    const requestId = crypto.randomUUID()
    try {
      const request: OptimizationRequest = {
        request_id: requestId,
        as_of: date,
        mode: form.mode,
        delivery_deadline: form.deliveryDate,
        ...(bookingMode ? { booking_schedule: {
          booking_offsets: form.bookingOffsets,
          ...(tideOptInAllowed && form.useSyntheticHaldiaTides ? { use_synthetic_haldia_tides: true } : {}),
        } } : {}),
        cargo: {
          cargo_request_id: `cargo-${requestId}`,
          quantity_tonnes: quantity,
          commodity: form.commodity,
          weight_basis: form.basis,
          moisture_percent: moisture,
        },
        planning: {
          destination_port_id: form.portId,
          vessel_ids: vesselIds,
          ...(context ? { transportation_context: context } : {}),
          berth_ids: [berthId],
        },
      }
      const outcome = await runOptimization(request)

      if (outcome.type === 'result') setOriginal({ request, result: outcome.data })
      else if (outcome.type === 'input-error') setError(outcome)
      else if (outcome.type === 'server-error') {
        setError({ title: 'Optimization error', messages: [outcome.message] })
      } else {
        setError({
          title: 'Could not reach the backend',
          messages: ['Check that the FastAPI server is running and try again.'],
        })
      }
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="dashboard3">
      <header className="dashboard-header">
        <div className="page-width header-content">
          <div>
            <p className="product-name">FreightIQ / Dashboard 3</p>
            <h1>Vessel &amp; Berth Optimization</h1>
          </div>
          <div className="shipment-origin">
            <p>{origin || coastalDirect ? 'Evaluated origin' : 'Origin port (reference)'}</p>
            <strong>{origin?.name ?? (coastalDirect ? 'Awaiting a priced sailing' : hayPoint.name)}</strong>
          </div>
        </div>
      </header>

      <main className="page-width page-content">
        <p className="muted">Synthetic results for testing only.</p>
        <div className="workspace">
          <form className="card planning-form" onSubmit={submit} onChange={clearResult} noValidate>
            <fieldset disabled={loading}>
              <label>Optimization mode<select aria-label="Optimization mode" value={form.mode} onChange={event => {
                setForm({ ...form, mode: event.target.value as Mode, useSyntheticHaldiaTides: false })
              }}>{Object.entries(modeLabels).map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select></label>
            </fieldset>
            <fieldset className="candidate-fields" disabled={loading}>
              <legend>Cargo and shipment details</legend>
              <div className="form-grid">
                <label>Destination port<select aria-label="Destination port" disabled={!catalog} value={catalog ? form.portId : ''} onChange={event => {
                  changePort(event.target.value)
                }}>
                  {!catalog && <option value="">Catalog unavailable</option>}
                  {destinations.map(option => option && <option key={option.id} value={option.id}>{option.name}</option>)}
                </select></label>
                <label>Cargo quantity (tonnes)<input type="number" min="0" step="any" required value={form.quantity} onChange={event => setForm({ ...form, quantity: event.target.value })} /></label>
                <label>Commodity<select aria-label="Commodity" value={form.commodity} onChange={event => {
                    setForm({ ...form, commodity: event.target.value as Commodity, useSyntheticHaldiaTides: false })
                }}>
                  {commodities.map(option => <option key={option.id} value={option.id}>{option.name}</option>)}
                </select></label>
                <label>Weight basis<select aria-label="Weight basis" value={form.basis} onChange={event => setForm({ ...form, basis: event.target.value as WeightBasis })}><option value="WMT">WMT · Wet metric tonnes</option><option value="DMT">DMT · Dry metric tonnes</option></select></label>
                <label>Moisture (%)<input type="number" min="0" max="99.99" step="any" required value={form.moisture} onChange={event => setForm({ ...form, moisture: event.target.value })} /><small>Required for WMT/DMT conversion.</small></label>
              </div>
              <div className="mt-3">
                <div className="vessel-options" role="group" aria-label="Vessel candidates">
                  {availableVesselIds.map(id => (
                    <label key={id}>
                      <input type="checkbox" name="vesselCandidate" checked={selectedVessels.includes(id)} onChange={event => {
                        const vesselIds = event.target.checked
                          ? [...form.vesselIds, id]
                          : form.vesselIds.filter(selected => selected !== id)
                        setForm({ ...form, vesselIds })
                      }} />
                      {vesselNames[id]}
                      {showForecastCoverage && !forecastScenarios.some(option => option.port_id === form.portId
                        && option.commodity === form.commodity && option.vessel_id === id) && <small> · No frozen forecast</small>}
                    </label>
                  ))}
                </div>
                <label>Berth
                  <input type="text" value={berth ? `${berth.name} (${port?.name})` : 'Unavailable'} readOnly />
                </label>
                {bookingMode && !forecastScenarios.length && <small>The frozen forecast catalog is unavailable.</small>}
                {!bookingMode && port && <small>
                  {context ? 'Vessels are checked against the selected shipment schedule.'
                    : transportation ? 'Priced schedules require a compatible Haldia shipment context.'
                    : haldia ? port.reason : catalog?.direct_rate_notice}
                </small>}
              </div>
            </fieldset>

            <fieldset className="candidate-fields" disabled={loading}>
              <legend>Shipment Schedule</legend>
              <div className="grid grid-cols-2 gap-3">
                <label>Assessment date<input type="date" required value={form.date}
                  onChange={event => setForm({ ...form, date: event.target.value, useSyntheticHaldiaTides: false })} /></label>
                <label>Delivery date<input type="date" required min={form.date || undefined} value={form.deliveryDate}
                  onChange={event => setForm({ ...form, deliveryDate: event.target.value })} /></label>
              </div>
              <small className="mt-2">Use the planning or forecast reference date and the latest acceptable delivery date.</small>
            </fieldset>

            {transportation && <fieldset className="candidate-fields" disabled={loading}>
              <legend>Transportation setup</legend>
              {hasTransportationContext ? (
                <label>Shipment context<select aria-label="Shipment context" value={context} onChange={event => {
                  setForm({ ...form, transportationContext: event.target.value })
                }}>
                  <option value="">Physical preview only</option>
                  {contexts.map(option => <option key={option.id} value={option.id}>{option.label}</option>)}
                </select>
                {selectedContext && <small>{selectedContext.route}</small>}
                {catalog && !contexts.length && <small>No priced transportation context is available.</small>}
                </label>
              ) : <small>Priced transportation contexts cover coking coal shipments to Haldia.</small>}
            </fieldset>}

            {bookingMode && <fieldset className="candidate-fields" disabled={loading}>
              <legend>Booking options</legend>
              <div className="vessel-options">
                {bookingOptions.map(option => <label key={option.days}>
                  <input type="checkbox" checked={form.bookingOffsets.includes(option.days)}
                    onChange={event => setForm({ ...form, bookingOffsets: event.target.checked
                      ? [...form.bookingOffsets, option.days]
                      : form.bookingOffsets.filter(days => days !== option.days) })} />{option.label}
                </label>)}
              </div>
              {haldiaBooking && booking && <label className="mb-3">
                <span><input type="checkbox" aria-describedby="haldia-tide-scope"
                  disabled={!tideOptInAllowed} checked={tideOptInAllowed && form.useSyntheticHaldiaTides}
                  onChange={event => setForm({ ...form, useSyntheticHaldiaTides: event.target.checked })} />
                  {' '}Use synthetic Haldia tide (demonstration only)</span>
                <small id="haldia-tide-scope">Assumes an 8 m draft limit for the {booking.as_of} assessment. Historical tide data is unavailable.</small>
              </label>}
              {booking && <button type="button" onClick={loadBookingExample}>Load booking example</button>}
            </fieldset>}

            {error && <div className="form-error" role="alert"><strong>{error.title}</strong><ul>{error.messages.map(message => <li key={message}>{message}</li>)}</ul></div>}
            <div className="form-actions">
              <button className="primary" type="submit" disabled={loading}>{loading ? 'Running optimization…' : 'Run Optimization'}</button>
              <button type="button" disabled={loading} onClick={() => {
                setForm(defaultForm)
                clearResult()
              }}>Reset</button>
            </div>
          </form>

          <div className="results-stack" aria-busy={loading}>
            {result && !result.selected_plan && (missingData.length > 0 || (
              hasTransportationContext && !context
            )) && <div className="notice" role="status">
              {hasTransportationContext && !context &&
                <p>Select a Haldia shipment context to evaluate a priced schedule.</p>}
              {missingData.length > 0 && <details>
                <summary>Scheduling and data details</summary>
                {[...new Set(missingData)].map(warning => <p key={warning}>{warning}</p>)}
              </details>}
            </div>}
            {result ? (context
              ? <TransportationResults result={result as TransportationResult} />
              : <OptimizationResults result={result as Recommendation} mode={form.mode}
                  commodity={catalog?.commodities.find(option => option.id === form.commodity)?.name} />) : (
              <section className="card results-empty">
                <h2>Recommended delivery plan</h2>
                <p role="status">
                  {loading ? 'Evaluating vessel candidates…' : error ? 'No result for this request.' : 'Run optimization to see a plan, costs and candidate decisions.'}
                </p>
              </section>
            )}

            {!bookingMode && <Baselines rows={result?.baseline_comparisons ?? []} />}

            {original?.result.selected_plan && original.result.expected_cost !== null
              ? <WhatIfAnalysis key={original.request.request_id} request={original.request} original={original.result} />
              : <section className="card">
                <h2>What-if Analysis</h2>
                <p className="muted">Run an optimization with a priced recommendation to compare a different quantity or moisture percentage.</p>
              </section>}
            <TransportationMap result={result} mode={form.mode} destinationId={form.portId} />
          </div>
        </div>
      </main>
    </div>
  )
}


