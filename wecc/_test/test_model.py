"""Fast tests of the WECC network model on small made-up networks"""

import importlib

import numpy as np
import pandas as pd
import pytest

from east import attach

from wecc import model as model_module
from wecc import network
from wecc.cli import main
from wecc import plants as plants_module
from wecc.model import DC,Model,add_dc_lines,dc_transfers,geothermal,optimize

from conftest import TIMES,make_lines,make_nodes

demand_module = importlib.import_module("wecc.demand") # `wecc.demand` is the function

@pytest.fixture(name="offline")
def fixture_offline(parts,monkeypatch):
    """Model data without downloads: the dam has 4,000 MW in every hour"""
    def renewable(gens,times):
        out = np.zeros((len(times),len(gens)))
        out[:,(gens.group=="hydro").values] = 4000.0
        return out,np.full(len(gens),"test")
    monkeypatch.setattr(model_module,"assemble",lambda *args: parts)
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

def test_inventory(monkeypatch):
    """Operating units are added up by plant and technology, with the substations of the catalog"""
    units = pd.DataFrame([
        (1,"Dam","WA","BPAT","(OP) Operating","Conventional Hydroelectric","WAT",100.0,47.0,-120.0),
        (1,"Dam","WA","BPAT","(SB) Standby/Backup","Conventional Hydroelectric","WAT",50.0,47.0,-120.0),
        (2,"Sun","CA","CISO","(OP) Operating","Solar Photovoltaic","SUN",80.0,35.0,-118.0),
        (2,"Sun","CA","CISO","(OP) Operating","Batteries","MWH",40.0,35.0,-118.0),
        (3,"Old","CA","CISO","(OS) Out of service","Natural Gas Steam Turbine","NG",90.0,35.0,-118.0),
        (4,"East","IA","MISO","(OP) Operating","Onshore Wind Turbine","WND",90.0,42.0,-93.0),
        ],columns=["plant","plant_name","state","ba","status","technology","fuel","summer_mw","latitude","longitude"])
    monkeypatch.setattr(plants_module,"Form860m",lambda year,month: units)
    monkeypatch.setattr(plants_module,"capacity_factor",lambda plants,year,month: np.full(len(plants),.3))
    monkeypatch.setattr(plants_module,"region",lambda: pd.DataFrame(index=["53007","06029"]))
    monkeypatch.setattr(plants_module.catalog,"county_polygons",lambda: ([],[]))
    monkeypatch.setattr(plants_module.catalog,"locate",lambda x,y,*_: ["53007" if v < -119 else "06029" if v < -100 else "19153" for v in x])
    known = pd.DataFrame({"PLANT_CODE":["1","1"],"SUB_1":["RIVER","OTHER"],"SUB_2":["NOT AVAILABLE"]*2})
    out = plants_module.inventory(2025,8,known).set_index(["PLANT_CODE","PRIM_FUEL"])
    assert out.SUMMER_CAP.to_dict() == {(1,"WAT"):150.0,(2,"SUN"):80.0,(2,"MWH"):40.0}
    assert out.SUB_1.to_dict() == {(1,"WAT"):"RIVER",(2,"SUN"):"NOT AVAILABLE",(2,"MWH"):"NOT AVAILABLE"}

def test_dc_lines(parts):
    """What a DC line sends equals what it delivers, in either direction"""
    names = list(network.DC_LINES)
    out = add_dc_lines(parts,dict(zip(names,(1000.0,-500.0))))
    ends = out["generators"][out["generators"].group==DC]
    assert ends.NAME.tolist() == names and ends.Pmax_MW.tolist() == [1000,500]
    assert ends.bus.tolist() == [2,3] # Sylmar West, and Intermountain in reverse
    assert out["shares"][out["shares"].fips.isin(names)].bus.tolist() == [1,4]
    assert (out["hourly"][names] == [1000,500]).all(axis=None)
    assert len(parts["generators"]) == 3 and list(parts["hourly"]) == ["06037","06071"]

def test_transfers(parts,monkeypatch):
    """Known transfers are used; those of another month are calculated"""
    assert dc_transfers(parts) == network.DC_TRANSFERS[2025,8]
    later = parts|{"hourly":parts["hourly"].set_axis(TIMES+pd.Timedelta(days=31))}
    flows = pd.Series({"PACIFIC DC INTERTIE":10.4})
    monkeypatch.setattr(model_module,"optimize",lambda parts: {"dc_MW":flows})
    assert dc_transfers(later) == {"PACIFIC DC INTERTIE":10.0}

def test_optimize(offline):
    """The optimum meets the load within limits"""
    out = optimize(offline)
    load = offline["hourly"].iloc[0].sum()
    assert out["time"] == TIMES[0] and out["mismatch_MVA"] < 1e-3
    assert out["Pg_MW"].sum() == pytest.approx(load+out["losses_MW"]) and 0 < out["losses_MW"] < 0.1*load
    assert .95-1e-6 <= out["Vm_pu"].min() and out["Vm_pu"].max() <= 1.05+1e-6
    assert (out["Pg_MW"] <= out["ready"]+1e-3).all() and out["over_MVA"].max() < .1
    limits = pd.DataFrame(network.DC_LINES).T
    assert (out["dc_MW"].values <= limits[2].values.astype(float)+1e-3).all()
    assert (out["dc_MW"].values >= -limits[3].values.astype(float)-1e-3).all()

def test_optimize_uses_dc(offline,monkeypatch):
    """With weak AC lines, the DC lines carry the power, up to their limit"""
    weak = offline|{"branches":offline["branches"].assign(rate_MVA=300.0)}
    out = optimize(weak)
    assert out["dc_MW"].sum() > 1000
    free = out["cost"]+200*out["over_MVA"].sum()
    monkeypatch.setattr(model_module,"DC_LINES",{k:(*v[:2],100.0,100.0) for k,v in network.DC_LINES.items()})
    less = optimize(weak)
    assert less["dc_MW"].abs().max() <= 100.001
    assert less["cost"]+200*less["over_MVA"].sum() > free

def test_model(offline,tmp_path):
    """The model serves the county load at the peak, within limits, and writes its files"""
    model = Model()
    summary = model.summary()
    sent = sum(network.DC_TRANSFERS[2025,8].values())
    assert model.time == TIMES[0] and summary.converged and summary.shed_MW == pytest.approx(0,abs=1e-2)
    assert summary.load_GW == pytest.approx(offline["hourly"].iloc[0].sum()/1e3)
    assert summary.generators == 3 and summary.dc_lines_MW == pytest.approx(sent)
    assert (model.buses.Vm_pu-1).abs().max() <= .05
    # DC lines cancel, so plants supply the county load and the losses
    plants = model.generators.group != DC
    received = model.generators.Pg_MW[~plants].sum()-model.sent.sum()
    assert received == pytest.approx(0,abs=.01*sent)
    assert model.generators.Pg_MW[plants].sum()+received == pytest.approx(1e3*(summary.load_GW+summary.losses_GW),abs=1)
    assert model.generators.Pg_MW[0] <= 4000+1e-6
    assert not model.shares.fips.isin(network.DC_LINES).any()
    model.write(tmp_path)
    assert {x.name for x in tmp_path.iterdir()} == {"wecc_2025_08.py","buses.csv","branches.csv","generators.csv","load_shares.csv"}

@pytest.mark.usefixtures("offline")
def test_bad_time():
    """An early year, and a time that is not the start of an hour, are refused"""
    with pytest.raises(ValueError,match="2019"):
        Model("2018-07-01 00:00")
    with pytest.raises(ValueError,match="start of an hour"):
        Model("2025-08-01 00:30")

def test_profiles(tmp_path,monkeypatch):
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
        demand_module.profiles()
    value = 2.0
    assert demand_module.profiles().sum().tolist() == [3,6]
    count = len(calls)
    assert list(demand_module.profiles()) == ["06029","41039"] and len(calls) == count
    demand_module.profiles(refresh=True)
    assert len(calls) == count+2

def test_same_weekday():
    """Hours map to 2018 by weekday and hour, also at the ends of the year and on a leap day"""
    for year,month in ((2025,8),(2024,2),(2020,1),(2021,12)):
        times = demand_module.hours(year,month)
        base = demand_module.same_weekday(times)
        assert (base.year == 2018).all() and (base.day_of_week == times.day_of_week).all() and (base.hour == times.hour).all()
        away = np.abs(base.day_of_year-times.day_of_year)
        assert away.max() <= 7
    assert demand_module.same_weekday(demand_module.hours(2025,8))[0] == pd.Timestamp("2018-08-03",tz="UTC")

def test_fit():
    """Rows and columns get their sums, and zeros stay zero"""
    out = demand_module.fit([[1,1],[0,1]],np.array([3.0,1.0]),np.array([1.0,1.0]))
    assert out == pytest.approx(np.array([[2,1],[0,1]]),abs=1e-6)

def test_demand(monkeypatch):
    """The county loads add up to the reported demand less losses, in every hour"""
    names = ["A","B"]
    base = pd.DataFrame({"1":1.0,"2":2.0,"3":3.0},index=pd.date_range("2018-01-01",periods=8760,freq="h",tz="UTC"))
    told = pd.DataFrame({"A":np.linspace(5,9,len(TIMES)),"B":4.0},index=TIMES)
    monkeypatch.setattr(demand_module,"AUTHORITIES",names)
    monkeypatch.setattr(demand_module,"profiles",lambda: base)
    monkeypatch.setattr(demand_module,"reported",lambda year,month: told)
    monkeypatch.setattr(demand_module,"authorities",lambda *args: pd.DataFrame([[1,0],[.5,.5],[0,1]],index=list("123"),columns=names))
    out = demand_module.demand(2025,8)
    assert out.sum(axis=1).values == pytest.approx((1-demand_module.LOSSES)*told.sum(axis=1).values)
    # county 1 has half the load of authority A
    assert out["1"].values == pytest.approx((1-demand_module.LOSSES)*told.A.values/2)

def test_reported(monkeypatch):
    """A bad reading is replaced, and an authority without data is refused"""
    good = np.full(len(TIMES),100.0)
    good[5],good[9] = 9999,0
    monkeypatch.setattr(demand_module,"AUTHORITIES",["A"])
    monkeypatch.setattr(demand_module,"Form930",lambda *args,**kwargs: pd.DataFrame({"load_mw":good},index=TIMES))
    assert (demand_module.reported(2025,8).A == 100).all()
    good[:200] = np.nan
    with pytest.raises(ValueError,match="A reported no usable demand"):
        demand_module.reported(2025,8)

@pytest.mark.usefixtures("offline")
def test_cli_build(tmp_path,capsys):
    """`wecc build` prints the summary and writes the files"""
    assert main(["build","-o",str(tmp_path/"out")]) == 0
    assert "load_GW" in capsys.readouterr().out and (tmp_path/"out"/"wecc_2025_08.py").exists()
    assert main(["build","-t","2017-01-01"]) == 1
    assert "ERROR [wecc]" in capsys.readouterr().err

@pytest.mark.usefixtures("offline")
def test_cli_opf(capsys,monkeypatch,parts):
    """`wecc opf` prints the flow of each DC line"""
    monkeypatch.setattr(model_module,"assemble",lambda year,month: parts)
    assert main(["opf"]) == 0
    text = capsys.readouterr().out
    assert all(x in text for x in network.DC_LINES) and "losses" in text
