import pytest
from scripts.http_experiment import episode
from src.lab_service import SCENARIOS,make_handler

@pytest.mark.parametrize('scenario',SCENARIOS)
def test_http_profile(scenario):
    x,rows=episode(scenario)
    assert len(rows)==3
    assert all('service_ms' in r for r in rows)
    if scenario=='NORMAL':assert all(r['status']==200 for r in rows) and x[:6]==[0]*6
    if scenario=='INC001':assert x[1]==3 and x[0]==1
    if scenario=='INC002':assert x[2]==3
    if scenario=='INC003':assert x[3]==2
    if scenario=='INC004':assert x[5]==3 and x[0]==1
    if scenario=='INC005':assert all(r['status']==200 for r in rows)
    if scenario=='INC006':assert x[4]==1

def test_unknown_profile_denied():
    with pytest.raises(ValueError):make_handler('x'*24,'unknown')
