"""County loads for the WECC model in a month

`demand` returns the hourly electric load (MW, hour-beginning, UTC) of every
county that `fips` labels `WECC`, one column per FIPS code. The total is measured,
and its division among counties is estimated:

  1. `profiles` is the 2018 load of each county from `loads.Total`, data centers
     included. An hour of another year takes the load of the same weekday and
     hour in 2018.

  2. `authorities` divides each county among the balancing authorities whose
     utilities serve it (EIA Form 861). `fit` adjusts the division so that both the
     profiles of the counties and the demand of the authorities are met as
     closely as the service territories allow.

  3. The loads of each balancing authority are scaled in every hour to the demand
     that it reported on EIA Form 930.

Examples
--------

    from wecc.demand import demand
    load = demand(2025,8).sum(axis=1)
    print(len(demand(2025,8).columns),load.idxmax(),round(load.max()/1e3,1))

outputs

    407 2025-08-22 00:00:00+00:00 134.5

Caveats
-------

  - Reported demand includes transmission losses, which the model adds again.
    `LOSSES` takes them out.

  - Load growth after 2018 is spread over a whole balancing authority. New data
    centers are not placed in their counties.

  - The division of a county among authorities is an estimate, because EIA does
    not publish sales by county.

  - `loads` needs NSRDB credentials the first time it calculates the data center
    loads (see https://www.eudoxys.com/weather), and `eia` needs an EIA API key
    for Form 930 (see https://www.eudoxys.com/eia).
"""

import logging
import re
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

from cache import Cache
from eia import Form861Sales,Form861Territory,Form930
from loads import Total

from east.demand import counties

YEAR = 2025
"""Default year"""

MONTH = 8
"""Default month"""

BASE_YEAR = 2018
"""Year of the county load profiles"""

LOSSES = 0.03
"""Transmission losses included in reported demand, as a fraction (ASSUMPTION)"""

SYSTEM = "WECC"
"""Label in `fips` of the counties of the model"""

AUTHORITIES = ["AVA","AZPS","BANC","BPAT","CHPD","CISO","DOPD","EPE","GCPD","IID","IPCO","LDWP","NEVP","NWMT",
    "PACE","PACW","PGE","PNM","PSCO","PSEI","SCL","SRP","TEPC","TIDC","TPWR","WACM","WALC","WAUW"]
"""Balancing authorities in the US part of WECC that report demand"""

THREADS = 8
"""Number of counties read at once"""

_logger = logging.getLogger(__file__)

def hours(year:int=YEAR,month:int=MONTH) -> pd.DatetimeIndex:
    """UTC hours of a month, each the beginning of the hour

    Exceptions
    ----------

      - `ValueError`: bad year or month (the first year is 2019, the first full
        one of Form 930)
    """
    if not isinstance(month,(int,np.integer)) or not 1 <= month <= 12:
        raise ValueError(f"month must be 1 to 12, not {month!r}")
    if not isinstance(year,(int,np.integer)) or year < 2019:
        raise ValueError(f"year must be 2019 or later, not {year!r}")
    start = pd.Timestamp(year=int(year),month=int(month),day=1,tz="UTC")
    return pd.date_range(start,start+pd.offsets.MonthBegin(1),freq="h",inclusive="left")

def region() -> pd.DataFrame:
    """`fips` table of the WECC counties, indexed by five-digit FIPS code"""
    table = counties()
    return table[table.SYSTEM==SYSTEM]

def profiles(refresh:bool=False) -> pd.DataFrame:
    """Hourly 2018 load of the WECC counties (MW), one column per FIPS code

    Arguments
    ---------

      - `refresh`: read the county loads again instead of the cached result

    Returns
    -------

      - `pandas.DataFrame`: one row per hour of 2018. The result is cached. The
        first run takes about five minutes.

    Exceptions
    ----------

      - `ValueError`: a county load is missing or negative
    """
    cache = Cache(["county_2018.parquet"],package="wecc",version=1)
    if not refresh and cache.download():
        try:
            return pd.read_parquet(cache.pathname)
        except Exception as err: # pylint: disable=broad-exception-caught
            _logger.debug(f"{cache=} {err}")
            cache.delete()
    table = region()
    def county(fips):
        return Total(table.ST[fips],table.COUNTY[fips])["elec_total_MW"].astype("float32")
    with ThreadPoolExecutor(THREADS) as pool:
        data = pd.DataFrame(dict(zip(table.index,pool.map(county,table.index))))
    bad = data.columns[(data.isna() | (data < 0)).any()]
    if len(bad):
        raise ValueError(f"load is missing or negative in counties {', '.join(bad)}")
    data.to_parquet(cache.pathname)
    return data

def same_weekday(times:pd.DatetimeIndex) -> pd.DatetimeIndex:
    """The hours of 2018 with the weekday and hour of TIMES, at most three days away in the year"""
    base = pd.DatetimeIndex([x.replace(year=BASE_YEAR,day=min(x.day,28)) for x in times])
    base += pd.to_timedelta(times.day-base.day,unit="D")
    away = (times.day_of_week-base.day_of_week+3)%7-3
    out = base+pd.to_timedelta(away,unit="D")
    # stay in the year at its ends
    out = out.where(out.year >= BASE_YEAR,out+pd.Timedelta(days=7))
    return out.where(out.year <= BASE_YEAR,out-pd.Timedelta(days=7))

def _key(name:str) -> str:
    """County name without case, accents, spaces, or punctuation"""
    name = pd.Series([name]).str.normalize("NFKD").str.encode("ascii","ignore").str.decode("ascii")[0].upper()
    return re.sub(r"[^A-Z]","",re.sub(r"\bSAINT\b","ST",name))

def fit(seed:np.ndarray,rows:np.ndarray,columns:np.ndarray,rounds:int=200) -> np.ndarray:
    """Scale a table so that its rows and columns have the given sums (iterative proportional fitting)

    Zeros stay zero, so both can not always be met. The columns are met last.
    COLUMNS is scaled to the total of ROWS.
    """
    out = np.asarray(seed,float).copy()
    columns = np.asarray(columns,float)*np.sum(rows)/np.sum(columns)
    for _ in range(rounds):
        out *= (rows/np.maximum(out.sum(axis=1),1e-12))[:,None]
        out *= columns/np.maximum(out.sum(axis=0),1e-12)
    return out

def authorities(year:int,weight:pd.Series,energy:pd.Series) -> pd.DataFrame:
    """Share of each county's load in each balancing authority

    Arguments
    ---------

      - `year`: year of the Form 861 sales and service territories

      - `weight`: load of each county, by FIPS code

      - `energy`: demand of each authority

    Returns
    -------

      - `pandas.DataFrame`: one row per county, one column per code in
        `AUTHORITIES`; each row sums to 1. A county that no utility of these
        authorities serves takes the shares of the nearest county that has one.
    """
    table = region()
    sales = Form861Sales(year).reset_index()
    sales = sales[sales.part.isin(["A","C","D"]) & sales.ba.isin(AUTHORITIES) & (sales.utility < 88888)]
    sold = sales.groupby(["utility","state","ba"]).tot_energy_mwh.sum().clip(lower=0).rename("mwh").reset_index()
    served = Form861Territory(year).reset_index()[["utility","state","county"]]
    fips = {(s,_key(c)):f for f,s,c in zip(table.index,table.ST,table.COUNTY)}
    served["fips"] = [fips.get((s,_key(str(c)))) for s,c in zip(served.state,served.county)]
    served = served.dropna(subset="fips").drop_duplicates(["utility","fips"])
    served["part"] = served.fips.map(weight)
    served["part"] /= served.groupby(["utility","state"]).part.transform("sum")
    both = served.merge(sold,on=["utility","state"])
    out = both.assign(mwh=both.part*both.mwh).pivot_table(index="fips",columns="ba",values="mwh",aggfunc="sum",fill_value=0.0)
    out = out.reindex(columns=AUTHORITIES,fill_value=0.0)
    out = out[out.sum(axis=1) > 0]
    place = table[["LAT","LON"]].astype(float)
    for missing in table.index.difference(out.index):
        away = (place.LAT[out.index]-place.LAT[missing])**2+((place.LON[out.index]-place.LON[missing])*.77)**2
        out.loc[missing] = out.loc[away.drop(missing,errors="ignore").idxmin()]
    out = out.loc[table.index]
    out[:] = fit(out.values,weight[table.index].values,energy[AUTHORITIES].values)
    return out.div(out.sum(axis=1),axis=0)

def reported(year:int=YEAR,month:int=MONTH) -> pd.DataFrame:
    """Demand that each of `AUTHORITIES` reported on Form 930 (MW), by hour

    A reading that is not positive, or is more than twice the 99th percentile, is
    replaced by interpolation.

    Exceptions
    ----------

      - `ValueError`: an authority has no demand in more than a tenth of the hours
    """
    times,out = hours(year,month),{}
    for name in AUTHORITIES:
        data = Form930(year,month,respondent=name)
        data.index = pd.DatetimeIndex(data.index).tz_convert("UTC")

        value = data["load_mw"][~data.index.duplicated()].reindex(times).astype(float)
        value = value.where((value > 0) & (value <= 2*value.quantile(0.99)))
        if value.isna().mean() > 0.1:
            raise ValueError(f"{name} reported no usable demand in {value.isna().sum()} hours of {times[0]:%Y-%m}")
        out[name] = value.interpolate(limit_direction="both")
    return pd.DataFrame(out)

def demand(year:int=YEAR,month:int=MONTH) -> pd.DataFrame:
    """Hourly load of the WECC counties in a month (MW), one column per FIPS code

    Arguments
    ---------

      - `year`: 2019 or later

      - `month`: 1 to 12

    Returns
    -------

      - `pandas.DataFrame`: one row per hour. In each hour, the sum is the demand
        reported by the balancing authorities less `LOSSES`.
    """
    times = hours(year,month)
    measured = reported(year,month)[AUTHORITIES]
    base = profiles().loc[same_weekday(times)]
    shares = authorities(year,base.sum().astype(float),measured.sum())
    base = base[shares.index].to_numpy(float)
    each = base@shares.values # MW of the profiles by hour and authority
    factor = (1-LOSSES)*measured.values/each
    _logger.debug(f"mean scale by authority: {dict(zip(AUTHORITIES,factor.mean(axis=0).round(2)))}")
    return pd.DataFrame(base*(factor@shares.values.T),index=times,columns=shares.index)
