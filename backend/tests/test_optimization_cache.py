
import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient
from backend.app.main import create_app
from backend.app.api.routes.optimization import get_optimization_service
from backend.app.database.freight_repository import FreightDataError
from backend.tests.test_optimization import BASE

@pytest.mark.parametrize('code',[
 'DATABASE_UNAVAILABLE','OPTIMIZATION_BUSY','OPTIMIZATION_TIMEOUT'])
def test_sanitized_error_headers(code):
 class Service:
  def optimize(self,query):raise FreightDataError(code,'Unavailable',503)
 app=create_app()
 app.dependency_overrides[get_optimization_service]=lambda:Service()
 with TestClient(app) as c:
  r=c.post('/api/v1/dashboard/overview/optimization',json=BASE)
 assert r.status_code==503 and r.headers['cache-control']=='no-store'
 assert r.json()=={'detail':{'code':code,'message':'Unavailable'}}

def test_route_validation_preserves_default_payload_and_unrelated_routes():
 app=create_app()
 router=APIRouter()
 from backend.app.schemas.optimization import OptimizationRequest
 @router.post('/validation-reference')
 def reference(query:OptimizationRequest):return {}
 app.include_router(router)
 with TestClient(app) as c:
  body=BASE|{'route_id':'unsupported'}
  expected=c.post('/validation-reference',json=body)
  actual=c.post('/api/v1/dashboard/overview/optimization',json=body)
  assert actual.status_code==expected.status_code==422
  assert actual.json()==expected.json()
  assert actual.headers['cache-control']=='no-store'
  assert 'cache-control' not in expected.headers
  assert 'cache-control' not in c.get('/api/health').headers
