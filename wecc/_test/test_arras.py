"""Fast tests of the Arras project of a month, on a small made-up network"""

import ast
import json

import numpy as np
import pandas as pd
import pytest

from east import arras as eastern

from wecc import arras
from wecc.cli import main
from wecc.model import DC

HOURS = pd.date_range("2018-07-01",periods=4,freq="h",tz="UTC")
"""Hours of the short month"""

@pytest.fixture(name="result")
def fixture_result(parts,monkeypatch):
    """Study of the short month, without EIA downloads"""
    def renewable(gens,times):
        out = np.zeros((len(times),len(gens)))
        out[:,(gens.group=="hydro").values] = 4000.0
        return out,np.full(len(gens),"test")
    real = eastern.hours
    monkeypatch.setattr(eastern,"hours",lambda month: real(month)[:len(HOURS)])
    monkeypatch.setattr(eastern,"renewable",renewable)
    monkeypatch.setattr(eastern,"authorities",lambda plants,group,number,buses,times: pd.Series("CISO",index=buses.index))
    return arras.study(7,parts=parts)

def test_study(result,parts):
    """DC lines are constant and in balance, and the county load is all there"""
    dc = (result.generators.tech==DC).values
    sent = result.generators.Pmax_MW[dc].sum()
    assert dc.sum() == 2 and np.allclose(result.schedule[:,dc].sum(axis=1),sent,rtol=1e-2)
    assert np.allclose(result.load.sum(axis=1)-sent,parts["hourly"].loc[HOURS].sum(axis=1))
    assert np.allclose(result.hours.generation_MW-result.hours.load_MW,result.hours.losses_MW,atol=1)

def test_save(result,tmp_path):
    """The project has both models, named for WECC"""
    path = tmp_path/"wecc_2018_07"
    assert arras.save(7,tmp_path,result=result) == str(path)
    record = json.loads((path/"arras-project.json").read_text())
    assert record["model"] == "wecc_2018_07.py" and record["description"].startswith("WECC")
    case,glm = ((path/"models"/f"wecc_2018_07{x}").read_text() for x in (".py","_qsts.glm"))
    assert ast.parse(case).body[-1].name == "wecc_2018_07"
    for text in (case,glm,json.dumps(record)):
        assert "Eastern" not in text and "eudoxys/east" not in text and "eudoxys/wecc" in text
    files = list((path/"data"/"wecc_2018_07_players").iterdir())
    assert files and glm.count("object multiplayer") == len(files)
    assert all(f"../data/wecc_2018_07_players/{x.name}" in glm for x in files)
    assert (path/"data"/"README.md").read_text().startswith("# How the WECC model was made")
    assert len(pd.read_csv(path/"data"/"wecc_2018_07_branches.csv")) == len(result.branches)

def test_overwrite(result,tmp_path):
    """An existing project is kept unless told otherwise, and its runs always"""
    path = arras.save(7,tmp_path,result=result)
    (tmp_path/"wecc_2018_07"/"runs"/"mine.txt").write_text("result")
    with pytest.raises(FileExistsError):
        arras.save(7,tmp_path,result=result)
    assert arras.save(7,tmp_path,result=result,overwrite=True) == path
    assert (tmp_path/"wecc_2018_07"/"runs"/"mine.txt").read_text() == "result"
    (tmp_path/"other").mkdir()
    with pytest.raises(FileExistsError,match="not an Arras project"):
        arras.save(7,tmp_path,"other",result=result,overwrite=True)

def test_bad_arguments(result,tmp_path):
    """Bad months and names are refused, and so is the study of another month"""
    with pytest.raises(ValueError,match="month"):
        arras.save(13,tmp_path)
    with pytest.raises(ValueError,match="name"):
        arras.save(7,tmp_path,"../x",result=result)
    with pytest.raises(ValueError,match="July"):
        arras.save(8,tmp_path,result=result)

def test_cli_needs_month(capsys):
    """`wecc arras` without a month is a usage error"""
    with pytest.raises(SystemExit) as err:
        main(["arras"])
    assert err.value.code == 2 and "--month" in capsys.readouterr().err
