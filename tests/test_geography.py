from app.geography import crosswalk
from pathlib import Path
def test_crosswalk():
    boundary,mapping=crosswalk(Path("data"))
    assert len(boundary)==251
    assert len(mapping)==256
    assert sum(row[3] for row in boundary)==51091769
    assert {r[0] for r in mapping if r[1]=="IC_PORT"}=={"28125","28155"}
    assert sum(r[3]=="hwaseong_union" for r in mapping)==4