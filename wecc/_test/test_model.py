"""Fast tests of the WECC network model on small made-up networks"""

import importlib

import numpy as np
import pandas as pd
import pytest

from east import attach

from wecc import model as model_module
from wecc import network
from wecc.cli import main
from wecc.model import DC,Model,add_dc_lines,geothermal

from conftest import TIMES,make_lines,make_nodes

demand_module = importlib.import_module("wecc.demand") # `wecc.demand` is the function

@pytest.fixture(name="offline")
def fixture_offline(parts,monkeypatch):
    """Model data without downloads: the dam has 4,000 MW in every hour"""
    def renewable(gens,times):
        out = np.zeros((len(times),len(gens)))
        out[:,(gens.group=="hydro").values] = 4000.0
        return out,np.full(len(gens),"test")
    monkeypatch.setattr(model_module,"assemble",lambda: parts)
    monkeypatch.setattr(model_module.arras,"renewable",renewable)
    return parts

def test_relabel():
    """WECC counties are the ones kept, and all others are outside"""
    table = pd.DataFrame({"SYSTEM":["WECC","EAST","ERCOT","AK"]})
    assert network.relabel(table).SYSTEM.tolist() == ["EAST","ERCOT","ERCOT","ERCOT"]
    assert table.SYSTEM.tolist() == ["WECC","EAST","ERCOT","AK"]

def test_name_unnamed():
    """Unnamed junctions become substations; taps and substations do not change"""
    nodes = make_nodes(["VINCENT","NOT AVAILABLE","TAP123","NOT AVAILABLE"]).assign(
        kind=["substation","junction","junction","junction"])
    out = network.name_unnamed(nodes)
    assert out.name.tolist() == ["VINCENT","UNNAMED2","TAP123","UNNAMED4"]
    assert out.kind.tolist() == ["substation","substation","junction","substation"]

def test_drop_dc():
    """Only the mislabeled DC line is dropped, whichever way it runs, and capacities follow"""
    nodes = make_nodes(["ADELANTO","INTERMOUNTAIN","MONA"])
    lines = make_lines([(1,2,500.0),(1,3,500.0),(2,3,345.0)])
    out,kept = network.drop_dc(nodes,lines)
    assert list(zip(kept.from_bus,kept.to_bus)) == [(1,3),(2,3)]
    assert out.base_kV.tolist() == [500,345,500] and out.line_MVA.tolist() == [2600,2600,5200]

def test_drop_dc_disconnects():
    """A network that only the DC line connects is an error"""
    nodes = make_nodes(["ADELANTO","INTERMOUNTAIN","MONA"])
    with pytest.raises(ValueError,match="not connected"):
        network.drop_dc(nodes,make_lines([(1,2,500.0),(2,3,345.0)]))

def test_geothermal():
    """Geothermal plants have their own group and cost, which `east.arras` can look up"""
    gens = pd.DataFrame({"PRIM_FUEL":["GEO","NG"],"group":["other","gas CC"],"cost":[60.0,28.0]})
    out = geothermal(gens)
    assert out.group.tolist() == ["geothermal","gas CC"] and out.cost.tolist() == [model_module.GEOTHERMAL,28.0]
    assert attach.COST["geothermal"] == model_module.GEOTHERMAL and attach.COST[DC] == 0

def test_in_service(monkeypatch):
    """A retired plant that ran in 2018 is in service; one that did not is unchanged"""
    data = pd.DataFrame({"plant":[1,1,2,4],"gen_mwh":[5.0,7.0,0.0,3.0]})
    monkeypatch.setattr(model_module,"Form923",lambda *args,**kwargs: data)
    plants = pd.DataFrame({"PLANT_CODE":["1","2","3","4"],"STATUS":["RE","RE","OP","SB"]})
    assert model_module.in_service(plants).STATUS.tolist() == ["OP","RE","OP","SB"]

def test_dc_lines(parts):
    """What a DC line sends equals what it delivers, and depends on the month's highest load"""
    names = list(network.DC_LINES)
    most = [x[2] for x in network.DC_LINES.values()]
    for month in (1,7):
        out = add_dc_lines(parts,month)
        ends = out["generators"][out["generators"].group==DC]
        assert ends.NAME.tolist() == names and ends.bus.tolist() == [2,4]
        assert out["shares"][out["shares"].fips.isin(names)].bus.tolist() == [1,3]
        assert out["hourly"][names].iloc[0].tolist() == pytest.approx(ends.Pmax_MW.tolist())
        if month == 1:
            assert ends.Pmax_MW.tolist() == pytest.approx(most)
        else:
            assert (ends.Pmax_MW.values < most).all()
    assert len(parts["generators"]) == 3 and list(parts["hourly"]) == ["06037","06071"]

def test_model(offline,tmp_path):
    """The model serves the county load at the peak, within limits, and writes its files"""
    model = Model()
    summary = model.summary()
    assert model.time == TIMES[0] and summary.converged and summary.shed_MW == pytest.approx(0,abs=1e-2)
    assert summary.load_GW == pytest.approx(offline["hourly"].iloc[0].sum()/1e3)
    assert summary.generators == 3 and summary.dc_lines_MW == pytest.approx(4900)
    assert (model.buses.Vm_pu-1).abs().max() <= .05
    # DC lines cancel, so plants supply the county load and the losses
    plants = model.generators.group != DC
    assert model.generators.Pg_MW[~plants].sum() == pytest.approx(4900,rel=1e-2)
    received = model.generators.Pg_MW[~plants].sum()-model.sent.sum()
    assert model.generators.Pg_MW[plants].sum()+received == pytest.approx(1e3*(summary.load_GW+summary.losses_GW),abs=1)
    assert model.generators.Pg_MW[0] <= 4000+1e-6
    assert not model.shares.fips.isin(network.DC_LINES).any()
    model.write(tmp_path)
    assert {x.name for x in tmp_path.iterdir()} == {"wecc_2018.py","buses.csv","branches.csv","generators.csv","load_shares.csv"}

@pytest.mark.usefixtures("offline")
def test_bad_time():
    """An hour outside 2018 is refused"""
    with pytest.raises(ValueError,match="2018"):
        Model("2019-07-01 00:00")

def test_demand(tmp_path,monkeypatch):
    """County loads are read once, then from the cache, and bad ones are refused"""
    table = pd.DataFrame({"ST":["CA","OR"],"COUNTY":["Kern","Lane"],"SYSTEM":"WECC"},index=["06029","41039"])
    calls = []
    def total(state,_):
        calls.append(state)
        return pd.DataFrame({"elec_total_MW":np.ones(3)*(1 if state=="CA" else value)},index=TIMES[:3])
    monkeypatch.setattr(demand_module.Cache,"CACHEDIR",str(tmp_path))
    monkeypatch.setattr(demand_module.Cache,"download",lambda self: (tmp_path/"wecc"/"1"/"county_2018.parquet").exists())
    monkeypatch.setattr(demand_module,"region",lambda: table)
    monkeypatch.setattr(demand_module,"Total",total)
    value = -1.0
    with pytest.raises(ValueError,match="41039"):
        demand_module.demand()
    value = 2.0
    assert demand_module.demand().sum().tolist() == [3,6]
    count = len(calls)
    assert list(demand_module.demand()) == ["06029","41039"] and len(calls) == count
    demand_module.demand(refresh=True)
    assert len(calls) == count+2

@pytest.mark.usefixtures("offline")
def test_cli_build(tmp_path,capsys):
    """`wecc build` prints the summary and writes the files"""
    assert main(["build","-o",str(tmp_path/"out")]) == 0
    assert "load_GW" in capsys.readouterr().out and (tmp_path/"out"/"wecc_2018.py").exists()
    assert main(["build","-t","2017-01-01"]) == 1
    assert "ERROR [wecc]" in capsys.readouterr().err
