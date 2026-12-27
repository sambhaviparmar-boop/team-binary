
from pathlib import Path
from datetime import date
import hashlib
import json
from types import SimpleNamespace
import pytest
from backend.app.services.optimization_research import ResearchConfiguration, CONFIG
from sprint3.tests.deterministic_fixtures import load_vessel, load_port, synthetic_cost_input, synthetic_cargo
from sprint3.optimization.optimization.solver import solve_deterministic
from sprint3.optimization.independent_verification.oracle import verify_milp_result

def test_exact_source_equivalence():
 c=ResearchConfiguration()
 for v in c.vessels: assert v==load_vessel(v.vessel_class)
 assert c.port==load_port('Paradip')
 assert c.cost_input()==synthetic_cost_input()
 for path,sha in c.manifest['original_sources'].items():
  assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==sha

@pytest.mark.parametrize('quantity,expected',[(10000,'OPTIMAL'),(300000,'INFEASIBLE')])
def test_solver_and_oracle(quantity,expected):
 c=ResearchConfiguration()
 request=c.prepare(synthetic_cargo(quantity),date(2026,12,5),['Supramax','Panamax','Capesize'])
 result=solve_deterministic(request)
 assert result.status.value==expected
 assert verify_milp_result(request,result).verified
 if quantity==10000:
  assert result.objective_value==918540
  assert {p.vessel.vessel_class for p in result.rejected_candidates}=={'Capesize'}

def test_forecast_boundary_and_scenario_compatibility():
 c=ResearchConfiguration()
 f=SimpleNamespace(route_id='AUS-HYD-PRD',commodity='thermal_coal',vessel_class='Panamax',
  forecast_origin=date(2026,1,1),observation_cutoff=date(2025,12,31),target_date=date(2026,1,31),
  horizon_days=30,q10=10,q50=20,q90=30)
 c.validate_forecast(f,date(2026,1,1))
 assert c.cost_input().charges[0].amount==100
 for key,value in [('route_id','AUS-HYD-HLD'),('vessel_class','Unknown'),('target_date',date(2026,2,1)),('horizon_days',45)]:
  other=SimpleNamespace(**(vars(f)|{key:value}))
  with pytest.raises(ValueError):c.validate_forecast(other,date(2026,1,1))
 with pytest.raises(ValueError):c.validate_date(date(2025,12,31))
 assert c.baseline_scope()['absolute_savings'] is None

def test_config_tampering_fails_closed(tmp_path):
 import shutil
 shutil.copytree(CONFIG,tmp_path/'v1')
 path=tmp_path/'v1/schedule.json'
 data=json.loads(path.read_text());data['charges']=[]
 path.write_text(json.dumps(data))
 with pytest.raises(ValueError):ResearchConfiguration(tmp_path/'v1')
