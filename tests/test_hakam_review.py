from pathlib import Path
import sys
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from hakam_review import Report,ROLES,official,blockers,validate_review,source_issues
from daily_editor import summarize

URL='https://www.uefa.com/uefachampionsleague/match/53915/'
def sample():
    item=dict(url=URL)
    batch=dict(rounds=[dict(items=[item]*21)],reserve=item,reserveRound=1,shorts=[1,5,9,13])
    r=dict(items=[dict(number=n,issue='ok',url=URL,evidence='match record',difficulty='easy')
                  for n in range(1,23)],packaging='clear',packaging_error=False)
    return batch,r

def test_easy_questions_and_no_metrics_can_ship(tmp_path):
    report=Report(tmp_path)
    report.performance(summarize([]))
    report.editorial(*sample(),[])
    assert len(report.rows)==11
    assert report.rows[ROLES[5]]['status']=='warning'
    assert report.rows[ROLES[0]]['status']=='warning'
    assert report.rows[ROLES[7]]['status']=='pending'

@pytest.mark.parametrize('url',['https://www.uefa.com.fake.com/match/123','http://uefa.com/invalid','https://uefa.com/','https://uefa.com@fake.org/abc'])
def test_unapproved_sources(url):
    assert not official(url)
    b,r=sample()
    r['items'][1]['url']=url
    assert source_issues(b,r)[0]['number']==2

def test_evidence_required():
    _,r=sample()
    validate_review(r)
    r['items'][0]['evidence']=''
    with pytest.raises(ValueError):validate_review(r)

def test_hold_ambiguous_only(tmp_path):
    b,r=sample()
    r['items'][1]['issue']='advice'
    r['items'][2]['issue']='ambiguous'
    assert [x['number'] for x in blockers(r)]==[3]
    with pytest.raises(ValueError):Report(tmp_path).editorial(b,r,[])

def test_no_mixed_cohorts():
    views=[dict(platform='YouTube',hours=35,viewCount=i) for i in range(8)]
    assert not summarize(views[:7]+[dict(platform='Instagram',hours=35,comments=99)])['baselines']
    assert summarize(views)['baselines'][0]['median']==3.5

def test_repair_preserves_twenty_questions_and_short_choices():
    from daily_editor import replace_items
    import copy
    b=dict(rounds=[dict(items=[dict(line=str(i)) for i in range(n)]) for n in [4,4,4,4,4,1]],shorts=[1,5,9,13])
    proposed=copy.deepcopy(b)
    for r in proposed['rounds']:
        for x in r['items']:x['line']='new'
    proposed['shorts']=[]
    fixed=replace_items(b,proposed,{14})
    assert fixed['rounds'][3]['items'][1]['line']=='new'
    assert fixed['shorts']==b['shorts']
    assert sum(x['line']=='new' for r in fixed['rounds'] for x in r['items'])==1

def test_only_verified_same_round_reserve(monkeypatch):
    import daily_editor as ed
    monkeypatch.setattr(ed,'validate',lambda *args:True)
    b,r=sample()
    b['reserve']=dict(url=URL,line='new')
    assert ed.use_reserve(b,r,{5},None) is None
    assert ed.use_reserve(b,r,{3},None)['rounds'][0]['items'][2]['line']=='new'
    r['items'][-1]['issue']='unsupported'
    assert ed.use_reserve(b,r,{3},None) is None
