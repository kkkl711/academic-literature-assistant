import sys, unittest, tempfile, json
from pathlib import Path
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from engine import evaluate, merge, safe_url, normalize_doi
from sources import request_url, parse_item

def record(i,language="中文"):
    # Fixture URLs and records have no scholarly meaning.
    title = f"模拟材料 {i}"
    fields = dict(title=title, authors="模拟作者", year=2024, venue="模拟来源")
    return dict(**fields, id=f"L{i:03}", language=language, scope="摘要", kind="J",
                source={**fields, "url":f"https://example.org/sample/{i}","checked":"2026-12-20"},
                points=[4,4,3,4,4], reason="自制样本", group=str(i), abstract="自制数据")

def study(*items):
    return dict(topic="模拟课题",target=2,simulation=True,items=list(items))

class LibraryTest(unittest.TestCase):
    def test_independent_source(self):
        x=record(1)
        self.assertEqual(evaluate(study(x))[0]["status"],"已核验")
        for field in ["title","authors","year","venue","doi","pages"]:
            a=deepcopy(x)
            a[field]="另一个值"
            a["source"][field]="原值"
            self.assertNotEqual(evaluate(study(a))[0]["status"],"已核验")
    def test_link_not_sufficient(self):
        x=record(1)
        x["source"].pop("authors")
        a=evaluate(study(x))[0]
        self.assertTrue(a["status"]!="已核验" and a["decision"]!="推荐")
    def test_fake_data_never_enters_real(self):
        self.assertNotEqual(evaluate({**study(record(1)),"simulation":False})[0]["status"],"已核验")
    def test_limits(self):
        for url in ["file:///D:/a", "javascript:alert(1)", "https://localhost/x","http://127.0.0.1/x","https://a:b@host.org/page","https://example.com/"]:
            self.assertFalse(safe_url(url))
        self.assertEqual(normalize_doi("https://doi.org/10.0000/DEMO"),"10.0000/demo")
    def test_ranking_and_diversity(self):
        a,b,c,d=[record(i) for i in range(1,5)]
        b["group"]=a["group"]
        c["points"]=[3,4,4,4,4]
        d["source"]["title"]="不一致"
        results=evaluate(study(a,b,c,d))
        self.assertEqual([r["id"] for r in results if r["decision"]=="推荐"],["L001","L003"])
        self.assertEqual(results[-1]["status"],"冲突")
    def test_quota_and_insufficient(self):
        a,b,c=record(1),record(2),record(3,"英文")
        c["points"]=[3,3,3,3,3]
        r=evaluate({**study(a,b,c),"min_english":1})
        self.assertEqual(r[2]["decision"],"推荐")
        a["scope"]="题录"
        a.pop("abstract")
        self.assertIsNone(evaluate(study(a))[0]["score"])
    def test_duplicates(self):
        x=record(1)
        y={**x,"id":"L002","title":"另一条"}
        x["doi"]=y["doi"]="10.0000/test"
        self.assertRaises(ValueError,merge,study(x),study(y))
    def test_network_policy(self):
        self.assertIn("query.bibliographic=",request_url(query="自制 样本"))
        self.assertRaises(ValueError,request_url,doi="https://example.org/a")
        a=parse_item({"title":["示例"],"author":[{"given":"A","family":"Test"}],"issued":{"date-parts":[[2024]]}})
        self.assertEqual(a["year"],2024)
        self.assertNotIn("source",a)
