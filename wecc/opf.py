"""AC optimal power flow that decides the flow of the DC lines

`solve` finds the plant output, bus voltages, and DC line flows with the least
cost in one hour, on the full network. The AC power flow equations are met at
every bus. It minimizes

  - the cost of each plant: its marginal cost at half output, rising by
    `east.arras.CURVATURE` from there to full output, and

  - OVERLOAD for each MVA by which a branch exceeds its rating,

subject to

  - real and reactive power balance at every bus,

  - bus voltage within VMIN and VMAX,

  - plant output within what is available, and reactive output within the limits
    of `east.powerflow`, and

  - DC line flow within the limits of `wecc.network.DC_LINES`, without losses.

Load is served in full. Shunts are fixed. IPOPT solves the problem, with exact
derivatives from CasADi (https://web.casadi.org).

Caveats
-------

  - A rating can be exceeded at a price, because the typical ratings of some
    lines are too low for the load behind them (see `wecc/README.md`).

  - The solution is a local optimum. The problem is not convex.

  - Contingencies (N-1) are not considered.
"""

import logging

import casadi
import numpy as np
import pandas as pd
import scipy.sparse as sp

from east.arras import CURVATURE
from east.network import BASE_MVA
from east.powerflow import QMAX,QMIN,admittance

OVERLOAD = 200.0
"""Price of exceeding a rating ($/MVAh), as in `east.dispatch` (ASSUMPTION)"""

VMIN,VMAX = 0.95,1.05
"""Bus voltage limits (pu)"""

SMALL = 1.0
"""Plants with less than this available (MW) keep their output, to make the problem smaller"""

_logger = logging.getLogger(__file__)

def _split(matrix):
    """Conductance and susceptance of an admittance matrix, as CasADi sparse matrices"""
    matrix = sp.csc_matrix(matrix)
    return casadi.DM(sp.csc_matrix((matrix.data.real,matrix.indices,matrix.indptr),matrix.shape)), \
        casadi.DM(sp.csc_matrix((matrix.data.imag,matrix.indices,matrix.indptr),matrix.shape))

def solve(buses:pd.DataFrame,branches:pd.DataFrame,gens:pd.DataFrame,dc:pd.DataFrame,*,
        ready:np.ndarray,overload:float=OVERLOAD,options:dict=None) -> dict:
    """Solve the AC optimal power flow of an hour

    Arguments
    ---------

      - `buses`: `load_MW`, `load_MVAr`, `shunt_MVAr` (at 1 pu), and the starting
        point `Vm_pu` and `Va_deg`, by bus number from 1

      - `branches`: see `wecc.model.Model`

      - `gens`: `bus`, `cost`, and the starting point `Pg_MW`

      - `dc`: `from_bus`, `to_bus`, `min_MW`, `max_MW`, and the starting point `MW`

      - `ready`: what each plant can generate (MW)

      - `overload`: price of exceeding a rating ($/MVAh)

      - `options`: IPOPT options

    Returns
    -------

      - `dict`: `dc_MW`, `Pg_MW`, `Vm_pu`, `Va_deg`, `Qg_MVAr` (by bus),
        `over_MVA` (by branch), `cost` ($/h, without the price of overloads),
        `losses_MW`, `mismatch_MVA` (the largest), `price` ($/MWh, by bus),
        and `status`

    Exceptions
    ----------

      - `RuntimeError`: IPOPT found no solution
    """
    # pylint: disable=too-many-locals,too-many-statements
    n,m,g,d = len(buses),len(branches),len(gens),len(dc)
    ybus,yf,yt = admittance(branches,n)
    ybus = ybus+sp.diags(1j*buses.shunt_MVAr.values/BASE_MVA)
    ends = [branches[x].values-1 for x in ("from_bus","to_bus")]
    at = gens.bus.values-1
    ready = np.maximum(np.asarray(ready,float),0)
    slack = int(np.bincount(at,ready,n).argmax())

    # rectangular voltages make all constraints quadratic
    e,f = casadi.MX.sym("e",n),casadi.MX.sym("f",n)
    p,q,over,h = casadi.MX.sym("p",g),casadi.MX.sym("q",n),casadi.MX.sym("over",m),casadi.MX.sym("h",d)
    def place(rows,size):
        return casadi.DM(sp.csc_matrix((np.ones(size),(rows,np.arange(size))),(n,size)))
    def power(voltage,matrix):
        """Real and reactive power of V conj(Y V)"""
        real,imag = _split(matrix)
        i,j = real@e-imag@f,real@f+imag@e
        a,b = voltage
        return a*i+b*j,b*i-a*j
    pb,qb = power((e,f),ybus)
    balance = [place(at,g)@p-place(dc.from_bus.values-1,d)@h+place(dc.to_bus.values-1,d)@h-buses.load_MW.values/BASE_MVA-pb,
        q-buses.load_MVAr.values/BASE_MVA-qb]
    rate = branches.rate_MVA.values/BASE_MVA
    flows = []
    for end,matrix in zip(ends,(yf,yt)):
        x,y = power((e[end.tolist()],f[end.tolist()]),matrix)
        flows.append(x**2+y**2-(rate+over)**2)
    most = np.maximum(ready/BASE_MVA,0)
    slope = CURVATURE*gens.cost.values/np.maximum(2*most,1e-6)
    hourly = BASE_MVA*casadi.sum1(gens.cost.values*(1-CURVATURE/2)*p+np.where(most > 0,slope,0)*p**2)
    objective = (hourly+BASE_MVA*overload*casadi.sum1(over))/1e4

    v0 = buses.Vm_pu.values*np.exp(1j*np.radians(buses.Va_deg.values))
    v0 = v0*np.exp(-1j*np.angle(v0[slack]))
    p0 = np.clip(gens.Pg_MW.values/BASE_MVA,0,most)
    fixed = ready < SMALL
    qhi,qlo = QMAX*np.bincount(at,ready,n)/BASE_MVA,-QMIN*np.bincount(at,ready,n)/BASE_MVA
    q0 = np.clip((v0*np.conj(ybus@v0)).imag+buses.load_MVAr.values/BASE_MVA,qlo,qhi)
    s0 = [np.abs(v0[end]*np.conj(y@v0)) for end,y in zip(ends,(yf,yt))]
    over0 = np.maximum(np.maximum(*s0)-rate,0)+1e-3
    x0 = np.r_[v0.real,v0.imag,p0,q0,over0,dc.MW.values/BASE_MVA]
    free = np.full(n,2*VMAX)
    lower = np.r_[-free,-free,np.where(fixed,p0,0),qlo,np.zeros(m),dc.min_MW.values/BASE_MVA]
    upper = np.r_[free,free,np.where(fixed,p0,most),qhi,np.full(m,np.inf),dc.max_MW.values/BASE_MVA]
    lower[n+slack] = upper[n+slack] = 0 # angle reference
    lower[slack] = 0

    problem = {"x":casadi.vertcat(e,f,p,q,over,h),"f":objective,"g":casadi.vertcat(*balance,e**2+f**2,*flows)}
    low = np.r_[np.zeros(2*n),np.full(n,VMIN**2),np.full(2*m,-np.inf)]
    high = np.r_[np.zeros(2*n),np.full(n,VMAX**2),np.zeros(2*m)]
    level = 5 if _logger.isEnabledFor(logging.DEBUG) else 0
    solver = casadi.nlpsol("opf","ipopt",problem,{"print_time":0,
        "ipopt":{"print_level":level,"sb":"yes","tol":1e-6,"max_iter":500,"mu_init":1e-2,"bound_relax_factor":1e-8}|(options or {})})
    out = solver(x0=x0,lbx=lower,ubx=upper,lbg=low,ubg=high)
    status = solver.stats()["return_status"]
    if status not in ("Solve_Succeeded","Solved_To_Acceptable_Level"):
        raise RuntimeError(f"the AC optimal power flow has no solution ({status})")
    e,f,p,q,over,h = np.split(np.array(out["x"]).ravel(),np.cumsum([n,n,g,n,m]))
    v = e+1j*f
    link = np.bincount(dc.to_bus.values-1,h,n)-np.bincount(dc.from_bus.values-1,h,n)
    left = np.bincount(at,p,n)+link+1j*q-(buses.load_MW.values+1j*buses.load_MVAr.values)/BASE_MVA-v*np.conj(ybus@v)
    return {"dc_MW":pd.Series(h*BASE_MVA,index=dc.index),"Pg_MW":p*BASE_MVA,"Vm_pu":np.abs(v),"Va_deg":np.degrees(np.angle(v)),
        "Qg_MVAr":q*BASE_MVA,"over_MVA":over*BASE_MVA,
        "cost":float(BASE_MVA*np.sum(gens.cost.values*(1-CURVATURE/2)*p+np.where(most > 0,slope,0)*p**2)),
        "losses_MW":(p.sum()-buses.load_MW.sum()/BASE_MVA)*BASE_MVA,"mismatch_MVA":float(np.abs(left).max()*BASE_MVA),
        "price":-np.array(out["lam_g"]).ravel()[:n]*1e4/BASE_MVA,"status":status,"iterations":solver.stats()["iter_count"]}
