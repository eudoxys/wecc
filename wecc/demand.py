"""County loads for the WECC model, from `loads.Total`

`demand` returns the hourly 2018 total electric load (MW, hour-beginning, UTC)
of every county that `fips` labels `WECC`, one column per FIPS code. It is the
sum of the sectors of `loads.Total`, data centers included.

Examples
--------

    from wecc.demand import demand
    load = demand().sum(axis=1)
    print(len(demand().columns),load.idxmax(),round(load.max()/1e3,1))

outputs

    407 2018-07-24 23:00:00+00:00 148.3

Caveats
-------

  - The load corrections of `east.demand` are not used. They were for errors of
    `loads` that are fixed (https://github.com/eudoxys/loads/issues/89).

  - `loads` needs NSRDB credentials the first time it calculates the data
    center loads (see https://www.eudoxys.com/weather).
"""

import logging
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from cache import Cache
from loads import Total

from east.demand import counties

YEAR = 2018
"""Year of the loads"""

SYSTEM = "WECC"
"""Label in `fips` of the counties of the model"""

THREADS = 8
"""Number of counties read at once"""

_logger = logging.getLogger(__file__)

def region() -> pd.DataFrame:
    """`fips` table of the WECC counties, indexed by five-digit FIPS code"""
    table = counties()
    return table[table.SYSTEM==SYSTEM]

def demand(refresh:bool=False) -> pd.DataFrame:
    """Hourly load of the WECC counties (MW), one column per FIPS code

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
