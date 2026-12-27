import { exportRows, printExecutiveReport } from './reportExport'
export function ReportActions({kind,disabled=false,rows}:{kind:'executive'|'forecast'|'optimization';disabled?:boolean;rows?:()=> (string|number|null)[][]}) {
  return <div className="eo-report-actions"><button type="button" className="fiq-button" disabled={disabled} onClick={()=>{
    if(disabled)return
    if(kind==='executive')printExecutiveReport()
    else if(rows)exportRows(kind+'-research-snapshot',rows())
  }}>{kind==='executive'?'Print / Save executive report as PDF':kind==='forecast'?'Export forecast CSV':'Export optimization CSV'}</button></div>
}
