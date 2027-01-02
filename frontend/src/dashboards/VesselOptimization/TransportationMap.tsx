import { useEffect, useMemo, useState } from 'react'
import { divIcon } from 'leaflet'
import type { LatLngTuple } from 'leaflet'
import { MapContainer } from 'react-leaflet/MapContainer'
import { Marker } from 'react-leaflet/Marker'
import { Polyline } from 'react-leaflet/Polyline'
import { Popup } from 'react-leaflet/Popup'
import { TileLayer } from 'react-leaflet/TileLayer'
import { Tooltip } from 'react-leaflet/Tooltip'
import { useMap } from 'react-leaflet/hooks'
import 'leaflet/dist/leaflet.css'
import { findMapPort, hayPoint, mapPorts } from './portLocations'
import type { Mode, Recommendation, TransportationResult } from './optimizationApi'

type Result = Recommendation | TransportationResult
type PortPoint = typeof hayPoint

function position(port: PortPoint): LatLngTuple {
  return [port.latitude, port.longitude]
}

const mapPadding: [number, number] = [32, 44]
const indianPorts = mapPorts.filter(port => port !== hayPoint)

function FitPortMarkers({ bounds, mode }: { bounds: LatLngTuple[]; mode: Mode }) {
  const map = useMap()
  useEffect(() => {
    const fit = () => map.fitBounds(bounds, { padding: mapPadding, maxZoom: 10, animate: false })
    fit()
    map.on('resize', fit)
    return () => { map.off('resize', fit) }
  }, [map, bounds, mode])
  return null
}

const referenceIcon = divIcon({ className: 'route-map-pin', iconSize: [18, 18] })
const planIcon = divIcon({ className: 'route-map-pin in-plan', iconSize: [18, 18] })
const transferIcon = divIcon({ className: 'route-map-pin transfer', iconSize: [18, 18] })

export default function TransportationMap({ result, mode, destinationId }: {
  result: Result | null
  mode: Mode
  destinationId: string
}) {
  const [tilesFailed, setTilesFailed] = useState(false)
  const [alternativeFor, setAlternativeFor] = useState<Result | null>(null)
  const [viewChoice, setViewChoice] = useState<{ mode: Mode; onward: Result | null; detailed: boolean } | null>(null)
  const recommended = result && ['OPTIMAL', 'FEASIBLE'].includes(result.solver_status) ? result.selected_plan : null
  const isTransportation = mode === 'transportation'
  const lighterage = isTransportation && recommended && result?.alternatives.find(option =>
    'legs' in option && option.transportation_mode === 'lighterage'
  )
  const showingAlternative = Boolean(lighterage && alternativeFor === result)
  const plan = showingAlternative && lighterage && 'legs' in lighterage ? lighterage : recommended
  const transport = isTransportation && plan && 'legs' in plan ? plan : null
  const onward = transport?.transportation_mode === 'transshipment' ? result : null
  const detailed = viewChoice?.mode === mode && viewChoice.onward === onward ? viewChoice.detailed : Boolean(onward)
  const legs = transport?.legs ?? []
  const directOrigin = findMapPort(plan && 'origin_port_id' in plan ? plan.origin_port_id : null)
  const origin = directOrigin ?? findMapPort(transport?.legs[0]?.origin)
  const destination = findMapPort(destinationId)
  const coastalDirect = mode === 'deterministic' && destinationId === 'synthetic-haldia'
  const transfer = findMapPort(transport?.transfer?.intermediate_port)
  const mappedLegs = useMemo(() => (transport?.legs ?? []).map(leg => ({
    id: leg.id,
    from: findMapPort(leg.origin),
    to: findMapPort(leg.destination),
  })), [transport])
  const ports = useMemo(() => {
    const markers = new Set(detailed ? indianPorts : coastalDirect ? [] : [hayPoint])
    if (origin) markers.add(origin)
    if (destination) markers.add(destination)
    if (transfer) markers.add(transfer)
    for (const { from, to } of mappedLegs) {
      if (from) markers.add(from)
      if (to) markers.add(to)
    }
    return [...markers].filter(port => !detailed || port !== hayPoint)
  }, [detailed, coastalDirect, origin, destination, transfer, mappedLegs])
  const bounds = useMemo(() => ports.map(position), [ports])
  const connections = mappedLegs.flatMap(({ id, from, to }) =>
    from && to && from !== to ? [{ id, from, to }] : []
  )

  function chooseView(detailed: boolean) {
    setViewChoice({ mode, onward, detailed })
  }

  return (
    <section className="card" aria-labelledby="route-map-heading">
      <h2 id="route-map-heading">Vessel and route map</h2>
      <p className="muted">Lines are schematic and show connections between port reference points.</p>
      {coastalDirect
        ? <p className="muted mt-2">{directOrigin && destination
          ? `Evaluated synthetic coastal sailing: ${directOrigin.name} → ${destination.name}.`
          : 'Run a compatible Haldia direct shipment to display its evaluated coastal sailing.'}</p>
        : isTransportation
        ? <p className="muted mt-2">Green lines show the shipping legs returned for the displayed plan. Hay Point is a fixed reference. The existing Haldia transportation examples start at Paradip.</p>
        : <p className="muted mt-2">Overview shows the blue schematic connection from the Hay Point reference to the selected destination. Detailed view shows the destination among the nearby ports.</p>}
      <div className="form-actions" role="group" aria-label="Map view">
        <button type="button" className={!detailed ? 'primary' : undefined} aria-pressed={!detailed}
          aria-controls="shipment-route-map" onClick={() => chooseView(false)}>Overview Map</button>
        <button type="button" className={detailed ? 'primary' : undefined} aria-pressed={detailed}
          aria-controls="shipment-route-map" onClick={() => chooseView(true)}>Detailed Port Map</button>
      </div>
      <div className="route-map-shell mt-3" id="shipment-route-map">
        <MapContainer className="route-map" bounds={bounds} boundsOptions={{ padding: mapPadding, maxZoom: 10 }}
          minZoom={1} maxZoom={19} scrollWheelZoom={false}>
          <FitPortMarkers bounds={bounds} mode={mode} />
          <TileLayer
            url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
            referrerPolicy="strict-origin-when-cross-origin"
            eventHandlers={{ tileerror: () => setTilesFailed(true) }}
          />
          {!detailed && !isTransportation && !coastalDirect && destination && (
            <Polyline positions={[position(hayPoint), position(destination)]}
              pathOptions={{ color: '#1d5d92', weight: 3, dashArray: '3 7', interactive: false }} />
          )}
          {directOrigin && destination && (
            <Polyline positions={[position(directOrigin), position(destination)]}
              pathOptions={{ color: '#0e655a', weight: 4, dashArray: '7 8', interactive: false }} />
          )}
          {connections.filter(({ from, to }) => ports.includes(from) && ports.includes(to)).map(({ id, from, to }) => (
            <Polyline key={id} positions={[position(from), position(to)]}
              pathOptions={{ color: '#0e655a', weight: 4, dashArray: '7 8', interactive: false }} />
          ))}
          {ports.map(port => {
            const permanent = detailed || port === hayPoint || port === destination || port === directOrigin
            const direction = detailed
              ? port.id === 'paradip' ? 'left' : port.id === 'haldia' ? 'top' : 'right'
              : port === hayPoint ? 'left' : port === destination ? 'right' : 'top'
            const offset: [number, number] = direction === 'left' ? [-10, 0] : direction === 'right' ? [10, 0] : [0, -4]
            const roles = [
              ...(port === hayPoint ? ['Fixed origin reference'] : []),
              ...(port === origin ? ['Returned leg origin'] : []),
              ...(port === transfer ? ['Intermediate transshipment port'] : []),
              ...(port === destination ? ['Selected destination'] : []),
            ]
            return <Marker key={port.id} position={position(port)} title={port.name} alt={port.name}
              icon={port === transfer ? transferIcon : roles.length ? planIcon : referenceIcon}>
              <Tooltip key={`${permanent}-${direction}`} permanent={permanent} direction={direction} offset={offset}>
                {detailed ? port.name.replace(/ Port$/, '') : port.name}
              </Tooltip>
              <Popup>
                <strong>{port.name}</strong>
                <p>{roles.length ? roles.join(' · ') : 'Port reference point'}</p>
                <a href={port.source} target="_blank" rel="noreferrer">{port.sourceName}</a>
              </Popup>
            </Marker>
          })}
        </MapContainer>
      </div>
      {tilesFailed && <p className="notice mt-2" role="status">Some base map tiles could not load. Port markers and available connections still work.</p>}
      <p className="muted mt-2"><a href="https://www.openstreetmap.org/fixthemap" target="_blank" rel="noreferrer">Report a map issue</a></p>

      {plan ? <div className="mt-3">
        <h3>{showingAlternative ? 'Lighterage alternative' : 'Recommended plan'}</h3>
        <p className="capitalize">{plan.transportation_mode?.replaceAll('_', ' ') ?? 'Unavailable'} · {'vessel' in plan ? plan.vessel : plan.vessel_class}</p>
        {legs.length > 0 && <ol className="route-leg-list mt-2" aria-label="Transportation legs in order">
          {legs.map(leg => <li key={leg.id}>{leg.origin} → {leg.destination} · {leg.vessel}</li>)}
        </ol>}
        {isTransportation && !connections.length && <p className="muted mt-2">The response has no mappable shipping legs.</p>}
        {connections.length < legs.length && connections.length > 0 && <p className="muted mt-2">Some leg endpoints have no map reference point. The map connects the known endpoints.</p>}
        {transport?.transfer && <p className="mt-2">
          Transferred {transport.transfer.quantity.toLocaleString('en-US', { maximumFractionDigits: 3 })} {transport.transfer.basis}
          {' · '}{transport.transfer.mother_vessel} to {transport.transfer.connecting_vessel}
          {transfer ? ` · Transfer port ${transfer.name}` : ' · Exact transfer location unavailable'}
        </p>}
        {lighterage && <button type="button" className="mt-3" aria-pressed={showingAlternative}
          onClick={() => setAlternativeFor(showingAlternative ? null : result)}>
          {showingAlternative ? 'Show recommended plan' : 'Show lighterage alternative'}
        </button>}
      </div> : isTransportation && <p className="muted mt-3">Run a supported transportation scenario to display its shipping legs.</p>}
    </section>
  )
}

