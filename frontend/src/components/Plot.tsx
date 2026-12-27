import { useEffect, useRef, useState } from 'react'
import type { Data, Layout } from 'plotly.js'
import Plotly from 'plotly.js-basic-dist-min'

interface PlotProps {
  data: Data[]
  layout: Partial<Layout>
  label: string
}

/** Shared basic Plotly bundle: scatter, bar and pie traces. Memoize data/layout. */
export function Plot({ data, layout, label }: PlotProps) {
  const container = useRef<HTMLDivElement>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    const host = container.current
    if (!host) return
    const element = document.createElement('div')
    host.appendChild(element)
    let disposed = false
    setFailed(false)
    const observer = new ResizeObserver(() => { if (!disposed) Plotly.Plots.resize(element) })
    void Plotly.newPlot(element, data, { autosize: true, ...layout }, {
      displayModeBar: false, responsive: false,
    }).then(() => {
      if (disposed) Plotly.purge(element)
      else observer.observe(host)
    }).catch(() => { if (!disposed) setFailed(true) })
    return () => {
      disposed = true
      observer.disconnect()
      Plotly.purge(element)
      element.remove()
    }
  }, [data, layout])

  return (
    <div role="img" aria-label={label}>
      {failed && <p role="status" className="py-16 text-center text-slate-500">Chart unavailable. No data displayed.</p>}
      <div ref={container} className={failed ? 'hidden' : 'min-h-70 w-full'} />
    </div>
  )
}
