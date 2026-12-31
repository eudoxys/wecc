"""Power plants in service in a month, from EIA Form 860M

`inventory` returns the plants in WECC counties in the columns of the Eudoxys
plant catalog, so that `east.attach` can use them. The catalog itself is of 2022.
A plant has one row for each technology.

Caveats
-------

  - Form 860M lists generators of 1 MW and more. It gives net summer capacity.

  - The catalog names the substations of a plant, and Form 860M does not. A plant
    that is not in the catalog goes to the nearest substation that can carry it.
"""

import numpy as np
import pandas as pd
import shapely

from eia import Form860m,Form923
from generation.fuels import category

from east import catalog
from wecc.demand import region

def inventory(year:int,month:int,known:pd.DataFrame) -> pd.DataFrame:
    """Plants in WECC counties that are operating or on standby in a month

    Arguments
    ---------

      - `year`, `month`: month of the inventory

      - `known`: plants of the catalog, for the names of their substations

    Returns
    -------

      - `pandas.DataFrame`: one row per plant and technology, with the columns
        of the catalog that `east` uses
    """
    data = Form860m(year,month).reset_index()
    data = data.assign(STATUS=data.status.str.extract(r"\((\w+)\)")[0],TYPE=data.technology.str.upper())
    data = data[data.STATUS.isin(["OP","SB"]) & (data.summer_mw > 0) & data.latitude.notna() & data.longitude.notna()]
    data = data.sort_values("summer_mw",ascending=False,kind="stable")
    out = data.groupby(["plant","TYPE"],sort=False).agg(NAME=("plant_name","first"),STATE=("state","first"),
        BA=("ba","first"),STATUS=("STATUS","first"),PRIM_FUEL=("fuel","first"),SUMMER_CAP=("summer_mw","sum"),
        LATITUDE=("latitude","first"),LONGITUDE=("longitude","first")).reset_index()
    out = out.rename(columns={"plant":"PLANT_CODE"}).assign(OPER_CAP=out.SUMMER_CAP,X=out.LONGITUDE,Y=out.LATITUDE)
    fips,polygons = catalog.county_polygons()
    out["fips"] = catalog.locate(out.X,out.Y,fips,shapely.STRtree(polygons))
    out = out[out.fips.isin(region().index)].reset_index(drop=True)
    code = pd.to_numeric(known.PLANT_CODE,errors="coerce")
    names = known[["SUB_1","SUB_2"]].set_axis(code)
    names = names[names.index.notna() & ~names.index.duplicated()]
    for column in names:
        out[column] = out.PLANT_CODE.map(names[column]).fillna("NOT AVAILABLE")
    out["CAP_FACTOR"] = capacity_factor(out,year,month)
    return out

def capacity_factor(plants:pd.DataFrame,year:int,month:int) -> np.ndarray:
    """Mean capacity factor in the month of the plants of each fuel that are in Form 923

    It stands for the output of a wind, solar, or hydro plant that is not in Form 923.
    """
    data = Form923(year,month,by="plant",increments=False).reset_index()
    kind = {"wind":"WND","solar":"SUN","hydro":"WAT"}
    data["fuel"] = [kind.get(category(f,p)) for f,p in zip(data.fuel,data.pm)]
    energy = data.groupby([data.plant.astype(int),"fuel"]).gen_mwh.sum()
    pumped = plants.TYPE.str.contains("PUMPED")
    mwh = pd.Series([energy.get((p,f),np.nan) for p,f in zip(plants.PLANT_CODE,plants.PRIM_FUEL)],index=plants.index)
    found = mwh.notna() & ~pumped
    first = pd.Timestamp(year=year,month=month,day=1)
    factor = mwh[found].groupby(plants.PRIM_FUEL[found]).sum()/plants.SUMMER_CAP[found].groupby(plants.PRIM_FUEL[found]).sum()
    return plants.PRIM_FUEL.map(factor/first.days_in_month/24).clip(0,1).fillna(0).values
