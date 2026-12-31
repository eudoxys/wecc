"""Reduce the power line catalog to the network of WECC substations

The method is that of `east.network`, which does the work. This module selects
the WECC counties and decides which unnamed points are substations.

Unnamed substations
-------------------

The line catalog marks a tap as `TAPnnn`. It gives `NOT AVAILABLE` for a
substation whose name is not known, e.g., at the Diablo Canyon and Moss Landing
power plants. `east.network` treats both as junctions, which have no plants and
no load. That is acceptable in the East, but in WECC it moved 2.2 GW from Diablo
Canyon to a substation 123 km away. Here, an unnamed point that stays on the
network is a substation with the name `UNNAMEDn`, where `n` is its node number.

DC lines
--------

`east` leaves DC lines out, and so does this module. In WECC two of them carry
too much to ignore: without them, the AC power flow has no solution at the
highest load. `wecc.model.add_dc_lines` puts those in `DC_LINES` back as fixed
transfers.

The catalog marks the Intermountain-Adelanto line as AC. It is a 500 kV DC line
(https://www.hitachienergy.com/us/en/about-us/case-studies/intermountain-power-project).
As an AC line it would have more than 90 degrees across it. `MISLABELED` lists it,
and `drop_dc` removes it.

Caveats
-------

  - Lines to Canada, Mexico, the Eastern Interconnection, and ERCOT are left
    out, and so is the Trans Bay Cable, a DC line in San Francisco.
"""

import numpy as np
import pandas as pd

from east import network as eastern
from wecc.demand import SYSTEM

MISLABELED = [("INTERMOUNTAIN","ADELANTO",500.0)]
"""Ends and voltage (kV) of DC lines that the catalog marks as AC"""

DC_LINES = {
    "PACIFIC DC INTERTIE":("CELILO","SYLMAR WEST",3220.0,3100.0),
    "INTERMOUNTAIN DC LINE":("INTERMOUNTAIN","ADELANTO",2400.0,1400.0),
}
"""DC lines modeled as transfers: sending and receiving substation, and the most
they carry forward and in reverse (MW, the ratings of WECC paths 65 and 27). The
catalog ends the Pacific line at Sylmar East, 0.8 km from Sylmar West, where its
only line could not carry it."""

DC_TRANSFERS = {
    (2025,8):{"PACIFIC DC INTERTIE":3065.0,"INTERMOUNTAIN DC LINE":2400.0},
}
"""Transfer on each DC line (MW, positive from the sending substation) by year and
month, from `wecc.model.optimize` at the hour of highest load. A month that is not
here is calculated when it is needed."""

def relabel(county:pd.DataFrame) -> pd.DataFrame:
    """County table with the labels that `east.network` selects by

    `east.network.network` keeps the counties labeled `EAST`, and returns line
    ends in those labeled `ERCOT` as outside the network.
    """
    return county.assign(SYSTEM=np.where(county.SYSTEM==SYSTEM,"EAST","ERCOT"))

def name_unnamed(nodes:pd.DataFrame) -> pd.DataFrame:
    """Make the unnamed junctions substations, and leave the taps as they are"""
    unnamed = (nodes.kind=="junction") & ~nodes.name.str.fullmatch(r"TAP\d+")
    return nodes.assign(
        name=nodes.name.where(~unnamed,[f"UNNAMED{n}" for n in nodes.index]),
        kind=nodes.kind.where(~unnamed,"substation"),
        )

def drop_dc(nodes:pd.DataFrame,lines:pd.DataFrame) -> tuple[pd.DataFrame,pd.DataFrame]:
    """Drop the lines in `MISLABELED`, and update the line capacity of their ends

    Exceptions
    ----------

      - `ValueError`: the network is not connected without these lines
    """
    ends = [(frozenset(x),kv) for x,kv in zip(zip(nodes.name[lines.from_bus],nodes.name[lines.to_bus]),lines.kV)]
    lines = lines[[x not in [(frozenset(y[:2]),y[2]) for y in MISLABELED] for x in ends]].reset_index(drop=True)
    if len(set(eastern.union(len(nodes),zip(lines.from_bus-1,lines.to_bus-1)))) > 1:
        raise ValueError("the network is not connected without its DC lines")
    at = pd.concat([lines[[x,"kV","rate_MVA"]].set_axis(["bus","kV","MVA"],axis=1) for x in ("from_bus","to_bus")]).groupby("bus")
    return nodes.assign(base_kV=at.kV.max(),line_MVA=at.MVA.sum()),lines

def network(county:pd.DataFrame) -> tuple[pd.DataFrame,pd.DataFrame,pd.DataFrame]:
    """Build the network of nodes and lines

    Arguments
    ---------

      - `county`: `fips` county table indexed by FIPS code (see
        `east.demand.counties`)

    Returns
    -------

      - `tuple`: nodes, lines, and the plants in WECC counties, as in
        `east.network.network`
    """
    nodes,lines,plants,_ = eastern.network(relabel(county))
    nodes,lines = drop_dc(name_unnamed(nodes),lines)
    return nodes,lines,plants
