"""Build the WECC transmission network model

Examples
--------

    from wecc import Model
    model = Model("2025-08-22 00:00")
    print(model.summary())
    model.write("peak")

The first run downloads the catalogs, the county loads, and the EIA forms. After
that a build takes about a minute.

DC lines
--------

`optimize` runs an AC optimal power flow of the full network (see `wecc.opf`) at the
hour of highest load of a month. The flow that it gives each DC line is used for
every hour of the month.
"""

import logging
import os

import numpy as np
import pandas as pd

from east import arras,attach,powerflow
from east.case import write_case
from east.demand import counties
from east.dispatch import dispatch_with_losses
from east.network import split_voltages

from wecc import opf
from wecc.demand import MONTH,YEAR,demand,hours,region
from wecc.network import DC_LINES,DC_TRANSFERS,network
from wecc.plants import inventory

GEOTHERMAL = 5.0
"""Marginal cost of geothermal plants in $/MWh (ASSUMPTION, typical value).
`east` has no geothermal plants, and would put them in `other` at $60/MWh."""

FACTOR = 0.98
"""Load power factor (ASSUMPTION)"""

DC = "DC line"
"""Technology of the receiving end of a DC line"""

# `east.arras` looks costs up by technology
attach.COST.setdefault("geothermal",GEOTHERMAL)
attach.COST.setdefault(DC,0.0)

MUST_RUN = -20000.0
"""Cost ($/MWh) of the receiving end of a DC line in the dispatch, so low that it
always delivers what the line takes at the other end"""

NOTE = """WECC model (https://www.eudoxys.com/wecc) at {time}.
Loads: eudoxys/loads profiles, scaled to the demand on EIA Form 930. Generation:
least-cost DC dispatch, with losses shared among running units. Line, transformer, cost, and power factor data are
typical values. Shunts (Bs) are sized by the model, not taken from a catalog.
DC lines are a load at one end and a generator at the other."""

_logger = logging.getLogger(__file__)

def geothermal(gens:pd.DataFrame) -> pd.DataFrame:
    """Give geothermal plants their own technology group and cost"""
    hot = gens.PRIM_FUEL=="GEO"
    return gens.assign(group=gens.group.where(~hot,"geothermal"),cost=gens.cost.where(~hot,attach.COST["geothermal"]))

def assemble(year:int=YEAR,month:int=MONTH) -> dict:
    """Network, plants, county loads, and load shares of a month, before any solution

    Returns
    -------

      - `dict`: `nodes`, `buses`, `branches`, `generators` (each with its
        `bus`), `shares` (of county loads at buses), and `hourly` (load of each
        county in the month, MW). DC lines are not included (see `add_dc_lines`).
    """
    hourly = demand(year,month)
    nodes,lines,known = network(counties())
    buses,branches = split_voltages(nodes,lines)
    gens = geothermal(attach.generators(inventory(year,month,known),nodes))
    gens = attach.to_voltage(gens,buses).reset_index(drop=True)
    shares = attach.load_shares(buses,region(),hourly.max())
    return {"nodes":nodes,"buses":buses,"branches":branches,"generators":gens,"shares":shares,"hourly":hourly}

def dc_table(buses:pd.DataFrame) -> pd.DataFrame:
    """Buses at the ends of the DC lines, and their limits (MW), by name"""
    def bus(name):
        return buses.line_MVA[buses.name==name].idxmax()
    return pd.DataFrame([(bus(a),bus(b),-back,most) for a,b,most,back in DC_LINES.values()],
        index=list(DC_LINES),columns=["from_bus","to_bus","min_MW","max_MW"])

def add_dc_lines(parts:dict,transfers:dict) -> dict:
    """Add the DC lines as fixed transfers

    A DC line is a load where it takes power, and a plant of the same size, with no
    cost, where it delivers power. It has no losses.

    Arguments
    ---------

      - `parts`: the result of `assemble`, which is not changed

      - `transfers`: MW on each line of `wecc.network.DC_LINES`, negative if
        power goes from the receiving to the sending substation

    Returns
    -------

      - `dict`: `parts` with a row in `generators`, a row in `shares`, and a
        column in `hourly` for each DC line. The name of the line is in place of
        the FIPS code.
    """
    buses = parts["buses"]
    ends = dc_table(buses)
    plants,shares = [],[]
    for name,mw in transfers.items():
        source,sink = ends.from_bus[name],ends.to_bus[name]
        if mw < 0:
            source,sink = sink,source
        at = buses.loc[sink]
        plants.append({"NAME":name,"TYPE":"DC LINE","STATE":at.ST,"STATUS":"OP","PRIM_FUEL":"","group":DC,"cost":0.0,
            "Pmax_MW":abs(mw),"CAP_FACTOR":1.0,"bus":sink,"node":at.node,"bus_how":"DC line","bus_km":0.0,
            "LATITUDE":at.lat,"LONGITUDE":at.lon,"fips":at.fips})
        shares.append({"bus":source,"fips":name,"share":1.0,"how":"DC line"})
    return parts|{
        "generators":pd.concat([parts["generators"],pd.DataFrame(plants)],ignore_index=True),
        "shares":pd.concat([parts["shares"],pd.DataFrame(shares)],ignore_index=True),
        "hourly":parts["hourly"].assign(**{k:abs(v) for k,v in transfers.items()}),
        }

def available(gens:pd.DataFrame,time:pd.Timestamp) -> np.ndarray:
    """Capacity of each plant (MW) that can run in an hour

    Wind, solar, and hydro plants have what they generated: the EIA Form 923
    energy of the month with the hourly shape of Form 930 (see
    `east.arras.renewable`). Storage, pumped storage included, has none. All
    other plants have their full capacity.
    """
    times = hours(time.year,time.month)
    tech = arras.technology(gens)
    output,_ = arras.renewable(gens,times)
    ready = np.where(tech.isin(arras.RENEWABLE),output[times.get_loc(time)],gens.Pmax_MW)
    return np.where(tech.isin(arras.STORAGE),0.0,ready)

def bus_load(parts:dict,time:pd.Timestamp) -> tuple[np.ndarray,np.ndarray]:
    """County load, and power sent on DC lines, at each bus in an hour (MW)"""
    shares = parts["shares"]
    load = shares.fips.map(parts["hourly"].loc[time])*shares.share
    dc = shares.fips.isin(DC_LINES)
    return tuple(load[x].groupby(shares.bus[x]).sum().reindex(parts["buses"].index).fillna(0).to_numpy(copy=True)
        for x in (~dc,dc))

def operate(parts:dict,time:pd.Timestamp) -> tuple[dict,float,np.ndarray]:
    """Dispatch the plants of an hour, size the shunts, and solve the AC power flow

    Returns
    -------

      - `tuple`: the result of `east.powerflow.compensate`, the load not served
        (MW), and what each plant could generate (MW)
    """
    buses,branches,gens = parts["buses"],parts["branches"],parts["generators"]
    load = sum(bus_load(parts,time))
    ready = available(gens,time)
    offers = gens.assign(cost=gens.cost.where(gens.group!=DC,MUST_RUN))
    theta,_,pg,shed,_ = dispatch_with_losses(buses,branches,offers,load,ready)
    _logger.debug(f"dispatch done, {shed=:.2f} MW")
    slack = int(np.bincount(gens.bus.values-1,pg).argmax()) # the bus with the most generation
    return powerflow.compensate(buses,branches,gens,load,pg,ready,theta-theta[slack],slack,factor=FACTOR),shed,ready

def optimize(parts:dict,time:pd.Timestamp=None,start:float=0.5,**options) -> dict:
    """AC optimal power flow of an hour, which decides the flow of the DC lines

    Arguments
    ---------

      - `parts`: the result of `assemble`

      - `time`: hour of the month (default is that of the highest load)

      - `start`: DC flow at the starting point, as a fraction of the limit. The
        shunts are sized there.

      - `options`: `overload` and `options` of `wecc.opf.solve`

    Returns
    -------

      - `dict`: the result of `wecc.opf.solve`, with `time`, `ready`, and
        `shunt_MVAr`
    """
    time = parts["hourly"].sum(axis=1).idxmax() if time is None else time
    ends = dc_table(parts["buses"])
    ends["MW"] = start*ends.max_MW
    first = add_dc_lines(parts,ends.MW.to_dict())
    result,shed,ready = operate(first,time)
    if shed > 1:
        _logger.warning(f"the starting point does not serve {shed:.0f} MW of load")
    count = len(parts["generators"])
    load,_ = bus_load(first,time)
    buses = parts["buses"].assign(load_MW=load,load_MVAr=load*np.tan(np.arccos(FACTOR)),shunt_MVAr=result["shunt"],
        Vm_pu=np.abs(result["V"]),Va_deg=np.degrees(np.angle(result["V"])))
    out = opf.solve(buses,parts["branches"],parts["generators"].assign(Pg_MW=result["pg"][:count]),ends,
        ready=ready[:count],**options)
    return out|{"time":time,"ready":ready[:count],"shunt_MVAr":result["shunt"]}

def dc_transfers(parts:dict) -> dict:
    """Transfer on each DC line in the month of PARTS (MW)

    It is that of `wecc.network.DC_TRANSFERS`, or the result of `optimize` at the
    hour of highest load.
    """
    first = parts["hourly"].index[0]
    known = DC_TRANSFERS.get((first.year,first.month))
    return dict(known) if known else optimize(parts)["dc_MW"].round().to_dict()

class Model:
    """Solved model of the US part of WECC for one hour

    Attributes
    ----------

      - `buses`: one row per bus: `node` (substation), `name`, `kind`
        (`substation` or `junction`), `lat`, `lon`, `fips`, `base_kV`,
        `load_MW` (of counties), `dc_MW` (sent on DC lines), `shunt_MVAr` (at 1 pu, positive for capacitors), `Vm_pu`,
        and `Va_deg`

      - `branches`: one row per line or transformer (`type`): `r_pu`, `x_pu`,
        `b_pu` (100 MVA base), `rate_MVA`, `flow_MW`, and `loading`

      - `generators`: one row per plant, and one per DC line at its receiving
        end: `Pmax_MW`, `bus`, and `Pg_MW`

      - `shares`: share of each county's load at each bus
    """
    def __init__(self,time:str=None):
        """Build and solve the model

        Arguments
        ---------

          - `time`: UTC hour, e.g., `"2025-08-22 00:00"` (default is the hour of
            the highest load of August 2025)

        Exceptions
        ----------

          - `ValueError`: `time` is not the start of an hour of 2019 or later

          - `RuntimeError`: the dispatch or the AC power flow has no solution
        """
        if time is None:
            parts = assemble()
            self.time = parts["hourly"].sum(axis=1).idxmax()
        else:
            self.time = pd.Timestamp(time,tz="UTC")
            if self.time not in hours(self.time.year,self.time.month):
                raise ValueError(f"{time=} is not the start of an hour")
            parts = assemble(self.time.year,self.time.month)
        parts = add_dc_lines(parts,dc_transfers(parts))
        self.load,self.sent = bus_load(parts,self.time)
        self.result,self.shed_MW,_ = operate(parts,self.time)
        self.shares = parts["shares"][~parts["shares"].fips.isin(DC_LINES)]
        r = self.result
        self.buses = parts["buses"].assign(load_MW=self.load,dc_MW=self.sent,shunt_MVAr=r["shunt"],
            Vm_pu=np.abs(r["V"]),Va_deg=np.degrees(np.angle(r["V"])))
        mva = np.maximum(np.abs(r["s_from"]),np.abs(r["s_to"]))
        self.branches = parts["branches"].assign(flow_MW=r["s_from"].real,loading=mva/parts["branches"].rate_MVA)
        self.generators = parts["generators"].assign(Pg_MW=r["pg"])

    def summary(self) -> pd.Series:
        """Size and operating point of the model"""
        head = pd.Series({"time":self.time,"nodes":self.buses.node.nunique(),"buses":len(self.buses),
            "lines":int((self.branches.type=="line").sum()),
            "transformers":int((self.branches.type=="transformer").sum()),
            "generators":int((self.generators.group!=DC).sum()),
            "capacity_GW":self.generators.Pmax_MW[self.generators.group!=DC].sum()/1e3,
            "dc_lines_MW":self.sent.sum(),"shed_MW":self.shed_MW})
        return pd.concat([head,powerflow.summary(self.result,self.branches,self.load)])

    def write(self,folder:str):
        """Write the PYPOWER case `wecc_YYYY_MM.py` and the model tables to a folder"""
        os.makedirs(folder,exist_ok=True)
        stem = f"wecc_{self.time:%Y_%m}"
        write_case(os.path.join(folder,f"{stem}.py"),stem,NOTE.format(time=self.time),self.buses,
            self.branches,self.generators,self.load+self.sent,self.result,FACTOR)
        self.buses.round({"lat":5,"lon":5,"load_MW":4,"dc_MW":4,"Vm_pu":5,"Va_deg":4}).to_csv(os.path.join(folder,"buses.csv"))
        self.branches.round({"r_pu":8,"x_pu":8,"b_pu":8,"km":3,"flow_MW":2,"loading":3}).to_csv(
            os.path.join(folder,"branches.csv"),index=False)
        keep = ["PLANT_CODE","NAME","STATE","STATUS","PRIM_FUEL","group","Pmax_MW","CAP_FACTOR","cost","bus",
            "bus_how","bus_km","LATITUDE","LONGITUDE","fips","Pg_MW"]
        self.generators[keep].round({"CAP_FACTOR":4,"bus_km":2,"Pg_MW":3}).to_csv(
            os.path.join(folder,"generators.csv"),index=False)
        self.shares.round({"share":8,"km":1}).to_csv(os.path.join(folder,"load_shares.csv"),index=False)
