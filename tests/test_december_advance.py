import json
from pathlib import Path
import pytest
from hakam import advance_gate as gate
def test_no_second_upload(tmp_path):
    (tmp_path/'state').mkdir()
    path=tmp_path/'state'/'advance.json'
    m=dict(id="tm1",career_slot="2026-12-23T10:00:00+02:00",video_hash="test")
    assert gate.lookup(m,tmp_path) is None
    r=dict(sha256="test",at=m['career_slot'],batch="dec-2026",uploaded='2026-12-20T10:00:00+02:00')
    path.write_text(json.dumps({'tm1':r}))
    with pytest.raises(ValueError):gate.lookup(m,tmp_path)
    r.update(video='returned',verified=True)
    path.write_text(json.dumps({'tm1':r}))
    assert gate.receipt(gate.lookup(m,tmp_path))['youtube']=='returned'
    for change in [dict(video_hash='stale'),dict(id='tm2'),dict(career_slot="2026-12-24T10:00:00+02:00")]:
        with pytest.raises(ValueError):gate.lookup({**m,**change},tmp_path)
def test_full(tmp_path):
    (tmp_path/'state').mkdir()
    path=tmp_path/'state'/'advance.json'
    m=dict(id='cafe-day-2026-12-23-Full',day='2026-12-23',video_hash='full')
    rec=dict(batch='dec-2026',at='2026-12-23T13:00:00+02:00',video='test',verified=True,sha256='full')
    path.write_text(json.dumps({m['id']:rec}))
    assert gate.lookup(m,tmp_path)==rec
    with pytest.raises(ValueError):gate.lookup(dict(m,day='2026-12-25'),tmp_path)
