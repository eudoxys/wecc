"""Shared test setup

Set `WECC_CACHEDIR` to keep downloaded data in a folder other than the
`cache` package default (inside site-packages, so lost on every fresh
install, e.g., in CI).
"""

import os

import numpy as np
import pandas as pd
import pytest

try:
    from cache import Cache
except ImportError: # this package does not use the Eudoxys cache
    Cache = None

if Cache is not None and os.environ.get("WECC_CACHEDIR"):
    Cache.CACHEDIR = os.environ["WECC_CACHEDIR"]

TIMES = pd.date_range("2018-01-01","2019-01-01",freq="h",inclusive="left",tz="UTC")
"""Hours of 2018"""

def make_nodes(names,kind="substation"):
    """Node table with the given names"""
    n = len(names)
    return pd.DataFrame({"name":names,"kind":kind,"lat":np.linspace(34,45,n),"lon":-118.0,"fips":"06037",
        "ST":"CA","COUNTY":"Los Angeles","base_kV":500.0,"line_MVA":0.0},index=pd.Index(range(1,n+1),name="bus"))

def make_lines(rows):
    """Line table with the ends and voltage of each row"""
    return pd.DataFrame([(a,b,kv,.001,.01,.0,2600.0,100.0,1) for a,b,kv in rows],
        columns=["from_bus","to_bus","kV","r_pu","x_pu","b_pu","rate_MVA","km","circuits"])

@pytest.fixture(name="parts")
def fixture_parts():
    """The ends of both DC lines in a ring of 500 kV lines, with plants in the north and one in the south"""
    names = ["CELILO","SYLMAR WEST","INTERMOUNTAIN","ADELANTO"]
    buses = make_nodes(names).assign(line_MVA=5200.0,node=[1,2,3,4])
    branches = make_lines([(1,3,500.0),(3,4,500.0),(4,2,500.0),(2,1,500.0)]).assign(type="line")
    gens = pd.DataFrame({"NAME":["DAM","COAL","GAS"],"PLANT_CODE":[1,2,3],"TYPE":"","STATE":"CA","STATUS":"OP",
        "PRIM_FUEL":["WAT","BIT","NG"],"group":["hydro","coal","gas CC"],"cost":[1.0,25.0,28.0],
        "Pmax_MW":[6000.0,3000.0,4000.0],"CAP_FACTOR":0.5,"bus":[1,3,2],"node":[1,3,2],"bus_how":"nearest",
        "bus_km":0.0,"LATITUDE":40.0,"LONGITUDE":-118.0,"fips":"06037"})
    shares = pd.DataFrame({"bus":[2,4],"fips":["06037","06071"],"share":1.0,"how":"in county","km":np.nan})
    day = 1+np.cos(np.arange(len(TIMES))*2*np.pi/len(TIMES)) # highest on January 1, lowest in July
    hourly = pd.DataFrame({"06037":2000+500*day,"06071":1000+250*day},index=TIMES)
    return {"nodes":buses,"buses":buses,"branches":branches,"generators":gens,"shares":shares,"hourly":hourly}
