from pathlib import Path
from datetime import date
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from hakam_inventory import window

def test_stock_moves_one_day():
    previous=window(date(2026,12,15))
    new=window(date(2026,12,16))
    assert len(previous)==len(new)==7
    assert previous[1:]==new[:-1]
    assert new[-1]=='2026-12-23'

def test_new_year():
    assert window(date(2026,12,31))[0]=='2027-01-01'
