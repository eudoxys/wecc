"""Build the WECC transmission network model

Examples
--------

    from wecc import Model
    model = Model()
    print(model.summary())
    model.write("wecc_2018")

The first run downloads the catalogs and the county loads. After that a build
takes about half a minute.
"""

import logging
import os

import numpy as np
import pandas as pd

from eia import Form923

from east import arras,attach,powerflow
from east.case import write_case
from east.demand import counties
from east.dispatch import dispatch_with_losses
from east.network import split_voltages

from wecc.demand import YEAR,demand,region
from wecc.network import DC_LINES,network

GEOTHERMAL = 5.0
"""Marginal cost of geothermal plants in $/MWh (ASSUMPTION, typical value).
`east` has no geothermal plants, and would put them in `other` at $60/MWh."""

DC = "DC line"
"""Technology of the receiving end of a DC line"""

# `east.arras` looks costs up by technology
attach.COST.setdefault("geothermal",GEOTHERMAL)
attach.COST.setdefault(DC,0.0)

NOTE = """WECC model (https://www.eudoxys.com/wecc) at {time}.
Loads: eudoxys/loads 2018. Generation: least-cost DC dispatch, with losses
shared among running units. Line, transformer, cost, and power factor data are
typical values. Shunts (Bs) are sized by the model, not taken from a catalog.
DC lines are a load at one end and a generator at the other."""

_logger = logging.getLogger(__file__)

def geothermal(gens:pd.DataFrame) -> pd.DataFrame:
    """Give geothermal plants their own technology group and cost"""
    hot = gens.PRIM_FUEL=="GEO"
    return gens.assign(group=gens.group.where(~hot,"geothermal"),cost=gens.cost.where(~hot,attach.COST["geothermal"]))

def in_service(plants:pd.DataFrame) -> pd.DataFrame:
    """Mark the plants that generated in 2018 as operating

    The plant catalog is of 2022, and the loads are of 2018. Plants that EIA Form
    923 shows generating in 2018 are in service whatever the catalog says, e.g.,
    Navajo (2,250 MW), which has since retired.
    """
    data = Form923(YEAR,by="plant",increments=False).reset_index()
    energy = data.groupby(data.plant.astype(int)).gen_mwh.sum()
    ran = pd.to_numeric(plants.PLANT_CODE,errors="coerce").isin(energy.index[energy > 0])
    return plants.assign(STATUS=plants.STATUS.where(~ran | plants.STATUS.isin(attach.IN_SERVICE),"OP"))

def assemble() -> dict:
    """Network, plants, county loads, and load shares, before any solution

    Returns
    -------

      - `dict`: `nodes`, `buses`, `branches`, `generators` (each with its
        `bus`), `shares` (of county loads at buses), and `hourly` (2018 load of
        each county, MW). DC lines are not included (see `add_dc_lines`).
    """
    nodes,lines,plants = network(counties())
    buses,branches = split_voltages(nodes,lines)
    gens = geothermal(attach.generators(in_service(plants),nodes))
    gens = attach.to_voltage(gens,buses).reset_index(drop=True)
    hourly = demand()
    shares = attach.load_shares(buses,region(),hourly.max())
    return {"nodes":nodes,"buses":buses,"branches":branches,"generators":gens,"shares":shares,"hourly":hourly}

def add_dc_lines(parts:dict,month:int) -> dict:
    """Add the DC lines of `wecc.network.DC_LINES` as transfers

    A DC line is a load at its sending end and a plant of the same size, with no
    cost, at its receiving end. In every hour of a month it carries its largest
    transfer times the ratio of the highest load of the month to that of the
    year (ASSUMPTION). It has no losses.

    Arguments
    ---------

      - `parts`: the result of `assemble`, which is not changed

      - `month`: month of 2018

    Returns
    -------

      - `dict`: `parts` with a row in `generators`, a row in `shares`, and a
        column in `hourly` for each DC line. The name of the line is in place of
        the FIPS code.
    """
    buses,hourly = parts["buses"],parts["hourly"]
    total = hourly.sum(axis=1)
    factor = total[total.index.month==month].max()/total.max()
    def bus(name):
        return buses.line_MVA[buses.name==name].idxmax()
    plants,shares,loads = [],[],{}
    for name,(sending,receiving,most) in DC_LINES.items():
        end = bus(receiving)
        at = buses.loc[end]
        plants.append({"NAME":name,"TYPE":"DC LINE","STATE":at.ST,"STATUS":"OP","PRIM_FUEL":"","group":DC,"cost":0.0,
            "Pmax_MW":most*factor,"CAP_FACTOR":1.0,"bus":end,"node":at.node,"bus_how":"DC line","bus_km":0.0,
            "LATITUDE":at.lat,"LONGITUDE":at.lon,"fips":at.fips})
        shares.append({"bus":bus(sending),"fips":name,"share":1.0,"how":"DC line"})
        loads[name] = most*factor
    return parts|{
        "generators":pd.concat([parts["generators"],pd.DataFrame(plants)],ignore_index=True),
        "shares":pd.concat([parts["shares"],pd.DataFrame(shares)],ignore_index=True),
        "hourly":hourly.assign(**loads),
        }

def available(gens:pd.DataFrame,time:pd.Timestamp) -> np.ndarray:
    """Capacity of each plant (MW) that can run in an hour of 2018

    Wind, solar, and hydro plants have what they generated in 2018: the EIA Form 923
    energy of the month with the hourly shape of Form 930 (see
    `east.arras.renewable`). Storage, pumped storage included, has none. All
    other plants have their full capacity.

    `east.model.Model` uses the average output of the year instead. In WECC that
    leaves less capacity than load at the peak (146 GW for 148 GW).
    """
    times = arras.hours(time.month)
    tech = arras.technology(gens)
    output,_ = arras.renewable(gens,times)
    ready = np.where(tech.isin(arras.RENEWABLE),output[times.get_loc(time)],gens.Pmax_MW)
    return np.where(tech.isin(arras.STORAGE),0.0,ready)

class Model:
    """Solved model of the US part of WECC for one hour of 2018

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
    FACTOR = 0.98
    """Load power factor (ASSUMPTION)"""

    def __init__(self,time:str=None):
        """Build and solve the model

        Arguments
        ---------

          - `time`: UTC hour of 2018, e.g., `"2018-07-02 20:00"` (default is
            the hour of the highest total load)

        Exceptions
        ----------

          - `ValueError`: `time` is not an hour of 2018

          - `RuntimeError`: the dispatch or the AC power flow has no solution
        """
        parts = assemble()
        total = parts["hourly"].sum(axis=1)
        self.time = total.idxmax() if time is None else pd.Timestamp(time,tz="UTC")
        if self.time not in total.index:
            raise ValueError(f"{time=} is not an hour of 2018")
        parts = add_dc_lines(parts,self.time.month)
        self.buses,self.branches,self.generators = parts["buses"],parts["branches"],parts["generators"]
        shares = parts["shares"]
        load = shares.fips.map(parts["hourly"].loc[self.time])*shares.share
        dc = shares.fips.isin(DC_LINES)
        self.shares = shares[~dc]
        self.load,self.sent = (load[x].groupby(shares.bus[x]).sum().reindex(self.buses.index).fillna(0).to_numpy(copy=True)
            for x in (~dc,dc))
        self._solve()

    def _solve(self):
        """Dispatch the plants, size the shunts, and solve the AC power flow"""
        load = self.load+self.sent
        ready = available(self.generators,self.time)
        theta,_,pg,self.shed_MW,_ = dispatch_with_losses(self.buses,self.branches,self.generators,load,ready)
        _logger.debug(f"dispatch done, shed={self.shed_MW:.2f} MW")
        slack = int(np.bincount(self.generators.bus.values-1,pg).argmax()) # the bus with the most generation
        self.result = r = powerflow.compensate(self.buses,self.branches,self.generators,load,pg,ready,
            theta-theta[slack],slack,factor=self.FACTOR)
        self.buses = self.buses.assign(load_MW=self.load,dc_MW=self.sent,shunt_MVAr=r["shunt"],
            Vm_pu=np.abs(r["V"]),Va_deg=np.degrees(np.angle(r["V"])))
        mva = np.maximum(np.abs(r["s_from"]),np.abs(r["s_to"]))
        self.branches = self.branches.assign(flow_MW=r["s_from"].real,loading=mva/self.branches.rate_MVA)
        self.generators = self.generators.assign(Pg_MW=r["pg"])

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
        """Write the PYPOWER case `wecc_2018.py` and the model tables to a folder"""
        os.makedirs(folder,exist_ok=True)
        write_case(os.path.join(folder,"wecc_2018.py"),"wecc_2018",NOTE.format(time=self.time),self.buses,
            self.branches,self.generators,self.load+self.sent,self.result,self.FACTOR)
        self.buses.round({"lat":5,"lon":5,"load_MW":4,"dc_MW":4,"Vm_pu":5,"Va_deg":4}).to_csv(os.path.join(folder,"buses.csv"))
        self.branches.round({"r_pu":8,"x_pu":8,"b_pu":8,"km":3,"flow_MW":2,"loading":3}).to_csv(
            os.path.join(folder,"branches.csv"),index=False)
        keep = ["PLANT_CODE","NAME","STATE","STATUS","PRIM_FUEL","group","Pmax_MW","CAP_FACTOR","cost","bus",
            "bus_how","bus_km","LATITUDE","LONGITUDE","fips","Pg_MW"]
        self.generators[keep].round({"CAP_FACTOR":4,"bus_km":2,"Pg_MW":3}).to_csv(
            os.path.join(folder,"generators.csv"),index=False)
        self.shares.round({"share":8,"km":1}).to_csv(os.path.join(folder,"load_shares.csv"),index=False)
