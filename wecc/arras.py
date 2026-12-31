"""Save the WECC model as an Arras Energy project

`save` writes a project folder for one month of 2018 that the Arras Energy
editor (`arras`, https://github.com/arras-energy/arras) opens. It has the two
models of `east.arras`, which does the work and describes the method: one for
CVXOPF (`models/wecc_2018_MM.py`) and one for QSTS (`models/wecc_2018_MM_qsts.glm`).

Examples
--------

To save July 2018 in `~/arras-projects/wecc_2018_07`:

    from wecc import arras
    arras.save(7)

or, on the command line,

    wecc arras --month 7

Differences from `east.arras`
-----------------------------

  - The network has the substations and lines of 230 kV and above.

  - The DC lines of `wecc.network.DC_LINES` are constant transfers for the month: a
    load at one end, and a generator of technology `DC line` at the other. The
    load of the month in the project files includes what they send.

Caveats
-------

See the caveats of `east.arras`. They apply here too.
"""

import json
import os
import re
import shutil

import pandas as pd

from east import arras as eastern

from wecc.demand import YEAR
from wecc.model import add_dc_lines,assemble

KV = 230.0
"""Default lowest voltage of the network (kV)"""

def study(month:int,kv:float=KV,share:float=eastern.SHARE,parts:dict=None) -> eastern.Study:
    """One month of the reduced model, ready to write (see `east.arras.Study`)

    Arguments
    ---------

      - `month`: 1 to 12

      - `kv`: lowest voltage of the network (kV)

      - `share`: least share of an equivalent of lower-voltage lines

      - `parts`: the result of `wecc.model.assemble`, to make several studies
        without repeating it
    """
    eastern.hours(month) # refuses a bad month before the network is built
    return eastern.Study(month,kv,parts=add_dc_lines(parts or assemble(),month),share=share)

def _ours(text:str) -> str:
    """Name this model in the text that `east.arras` writes"""
    return text.replace("Eastern Interconnection","WECC").replace("eudoxys/east","eudoxys/wecc")

def save(month:int,root:str=eastern.ROOT,name:str=None,*,kv:float=KV,share:float=eastern.SHARE,
        storage:bool=False,overwrite:bool=False,result:eastern.Study=None) -> str:
    """Save a month of 2018 as an Arras project

    Arguments
    ---------

      - `month`: 1 to 12

      - `root`: folder of the projects (default `~/arras-projects`)

      - `name`: project name (default `wecc_2018_MM`)

      - `kv`: lowest voltage of the network (kV)

      - `share`: least share of an equivalent of lower-voltage lines: 0 keeps all of
        them, and more than 1 only those that join separate parts

      - `storage`: put storage in service (see the caveats of `east.arras`)

      - `overwrite`: replace the model and data files of an existing project;
        its `runs` and `outputs` are kept

      - `result`: a `study` to write (default is a new one)

    Returns
    -------

      - `str`: path of the project folder

    Exceptions
    ----------

      - `FileExistsError`: the project exists and `overwrite` is false

      - `ValueError`: bad `month`, `kv`, or `name`

      - `RuntimeError`: an hour has no AC power flow solution
    """
    # pylint: disable=too-many-arguments,too-many-locals
    times = eastern.hours(month)
    stem = f"wecc_{YEAR}_{month:02d}"
    name = name or stem
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}",name):
        raise ValueError(f"invalid project name {name!r}")
    path = os.path.join(os.path.expanduser(root),name)
    if os.path.exists(path):
        if not overwrite:
            raise FileExistsError(f"'{path}' exists (use overwrite to replace its model and data)")
        if not os.path.isfile(os.path.join(path,"arras-project.json")):
            raise FileExistsError(f"'{path}' is not an Arras project")
    result = result or study(month,kv,share)
    if result.times[0] != times[0]:
        raise ValueError(f"the study is for {result.times[0]:%B}, not month {month}")

    for folder in eastern.FOLDERS:
        os.makedirs(os.path.join(path,folder),exist_ok=True)
    data = os.path.join(path,"data",stem)
    def write(file,text):
        with open(os.path.join(path,file),"w",encoding="utf-8") as fh:
            fh.write(text)

    write(f"models/{stem}.py",_ours(eastern.case_text(result,stem,storage)))
    write(f"models/{stem}_qsts.glm",_ours(eastern.qsts_text(result,f"{stem}_qsts")))
    shutil.rmtree(f"{data}_players",ignore_errors=True)
    os.makedirs(f"{data}_players")
    for file,text in eastern.players(result).items():
        write(f"data/{stem}_players/{file}",text)

    buses,branches,gens = result.buses,result.branches,result.generators
    result.hours.round(4).to_csv(f"{data}_hours.csv")
    pd.DataFrame(result.schedule.round(3),index=result.times.rename("timestamp"),
        columns=[f"{b}_{t}".replace(" ","_") for b,t in zip(gens.bus,gens.tech)]).to_csv(f"{data}_dispatch.csv.gz")
    pd.DataFrame(result.geodata(),columns=["BUS_I","LAT","LON"]+eastern.GEOTAGS).to_csv(f"{data}_geodata.csv",index=False)
    result.busmap.round(5).to_csv(f"{data}_busmap.csv")
    branches = branches.assign(from_name=buses.name[branches.from_bus].values,to_name=buses.name[branches.to_bus].values)
    branches.set_axis(pd.RangeIndex(1,len(branches)+1,name="branch_i")).round(6).to_csv(f"{data}_branches.csv")
    gens.set_axis(pd.RangeIndex(1,len(gens)+1,name="gen_i")).round(3).to_csv(f"{data}_generators.csv")
    shutil.copy(os.path.join(os.path.dirname(__file__),"README.md"),os.path.join(path,"data","README.md"))
    write("arras-project.json",_ours(json.dumps(eastern.record(name,result,f"{stem}.py"),indent=2))+"\n")
    return path
