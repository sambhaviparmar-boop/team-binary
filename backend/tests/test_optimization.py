
from datetime import date
from types import SimpleNamespace
from dataclasses import replace
from fastapi.testclient import TestClient
import pytest
from backend.app.main import create_app
from backend.app.schemas.optimization import OptimizationRequest
from backend.app.services.optimization import OptimizationService, solve_verified
from backend.app.database.freight_repository import FreightDataError

BASE={'source':'research_csv','planning_timestamp':'2026-01-01T12:00:00+05:30',
 'forecast_origin':'2026-01-01','horizon_days':30,'commodity':'thermal_coal',
 'quantity_tonnes':10000,'weight_basis':'WMT','moisture_percent':10,
 'allowed_candidates':['Supramax','Panamax','Capesize']}

def test_real_boundary_route_and_forecast_substitution():
 with TestClient(create_app()) as client:
  response=client.post('/api/v1/dashboard/overview/optimization',json=BASE)
 assert response.status_code==200,response.text
 assert response.headers['cache-control']=='no-store'
 b=response.json()
 assert b['oracle_verified'] and b['operational_ready'] is False
 selected=b['selected_candidate'];rate=next(r['q50'] for r in b['forecast_provenance']['forecasts'] if r['vessel_class']==selected['vessel_class'])
 assert selected['total_cost']==pytest.approx(9000*rate+18000+500+20+20)
 assert len(b['rejected_candidates'])==1
 assert b['savings']['absolute_savings'] is None
 assert b['solver']['version']
 print('verified sample',selected['vessel_class'],selected['total_cost'],b['solver'])

def test_infeasible_and_oracle_disagreement():
 svc=OptimizationService(solve=solve_verified)
 result=svc.optimize(OptimizationRequest(**(BASE|{'quantity_tonnes':300000})))
 assert result.selected_candidate is None and result.status=='INFEASIBLE'
 svc.solve=lambda request:{'oracle_verified':False}
 with pytest.raises(FreightDataError) as e:svc.optimize(OptimizationRequest(**BASE))
 assert e.value.code=='OPTIMIZATION_VERIFICATION_FAILED'

@pytest.mark.parametrize('patch',[
 {'weight_basis':'INVALID'},{'moisture_percent':None},{'route_id':'AUS-HYD-HLD'},
 {'planning_timestamp':'2026-01-02T12:00:00+05:30'},
 {'allowed_candidates':['Handymax']},{'source':'other'},
])
def test_invalid_requests(patch):
 with TestClient(create_app()) as c:assert c.post('/api/v1/dashboard/overview/optimization',json=BASE|patch).status_code==422

def test_source_isolation_and_invalid_config_date():
 class BadHistory:
  def forecasts(self, query):raise FreightDataError('DATABASE_UNAVAILABLE','Unavailable',503)
 svc=OptimizationService(historical=BadHistory(),solve=solve_verified)
 with pytest.raises(FreightDataError) as e:svc.optimize(OptimizationRequest(**(BASE|{'source':'postgresql'})))
 assert e.value.code=='DATABASE_UNAVAILABLE'
 with pytest.raises(FreightDataError):svc.optimize(OptimizationRequest(**(BASE|{
  'forecast_origin':'2025-12-31','planning_timestamp':'2025-12-31T12:00:00+05:30'})))

def test_research_failed_integrity_is_rejected():
 class Research:
  def overview(self,q):return SimpleNamespace(integrity='failed')
 svc=OptimizationService(research=Research(),solve=solve_verified)
 with pytest.raises(FreightDataError):svc.optimize(OptimizationRequest(**(BASE|{'source':'rolling_research'})))

def test_archived_research_planning_availability_and_date_checks():
 from datetime import datetime, timezone
 from backend.app.schemas.forecast import ScenarioForecast
 class Row(ScenarioForecast):
  available_at: datetime
 row=Row(forecast_id='test-replay',route_id='AUS-HYD-PRD',origin_port='Hay Point',
  destination_port='Paradip',vessel_class='Panamax',commodity='thermal_coal',
  horizon_days=30,forecast_origin=date(2026,1,1),observation_cutoff=date(2025,12,31),
  target_date=date(2026,1,31),q10=10,q50=20,q90=30,raw_quantile_crossing=False,
  available_at=datetime(2026,1,1,0,tzinfo=timezone.utc))
 class Research:
  def overview(self,q):
   return SimpleNamespace(integrity='verified',forecasts=[row],source='rolling_research',
    revision='test-revision',manifest_sha256='a'*64,decision_cutoff=q.decision_cutoff,stale=True)
 svc=OptimizationService(research=Research(),solve=solve_verified)
 query=OptimizationRequest(**(BASE|{'source':'rolling_research','allowed_candidates':['Panamax']}))
 assert svc.optimize(query).selected_candidate['total_cost']==198540
 row.available_at=datetime(2026,1,2,tzinfo=timezone.utc)
 with pytest.raises(FreightDataError):svc.optimize(query)

def test_capacity_gate_and_deadline(monkeypatch):
 from backend.app.services import optimization as module
 class Busy:
  def acquire(self,blocking):return False
 monkeypatch.setattr(module,'_gate',Busy())
 with pytest.raises(FreightDataError) as e:OptimizationService().optimize(OptimizationRequest(**BASE))
 assert e.value.code=='OPTIMIZATION_BUSY'

def test_solver_process_deadline_is_sanitized(monkeypatch):
 from queue import Empty
 from backend.app.services import optimization as module
 class Queue:
  def get(self,timeout):raise Empty()
  def close(self):pass
 class Process:
  def start(self):pass
  def is_alive(self):return True
  def terminate(self):self.terminated=True
  def join(self):pass
 process=Process()
 class Context:
  def Queue(self):return Queue()
  def Process(self,**kwargs):return process
 monkeypatch.setattr(module.multiprocessing,'get_context',lambda method:Context())
 with pytest.raises(FreightDataError) as e:module.bounded_solve(None)
 assert e.value.code=='OPTIMIZATION_TIMEOUT'
 assert process.terminated
