from test_core import record, study, evaluate, merge
from pathlib import Path
from unittest import TestCase
from tempfile import TemporaryDirectory
from openpyxl import Workbook, load_workbook
import book, json

class Regression(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file=Path(tmp.name)/"output.xlsx"
    def test_public_source_records(self):
        fixture=Path(__file__).resolve().parents[1]/"examples/public.json"
        project=json.loads(fixture.read_text("utf8"))
        r=book.write(project,self.file)
        self.assertEqual([d["status"] for d in r],["已核验","已核验"])
        self.assertEqual(load_workbook(self.file).worksheets[1]["B3"].hyperlink.target,project["items"][0]["source"]["url"])
        project["items"][0]["source"]["authors"]="不一致测试"
        self.assertEqual(evaluate(project)[0]["status"],"冲突")
    def test_migration(self):
        w=Workbook()
        s=w.active
        s.title="文献总览"
        s.append(["模拟材料"])
        s.append(["文献编号","题名","人工批注"])
        s.append(["L09","模拟文献","原批注"])
        w.create_sheet("可引用观点").append(["文献编号","短摘"])
        w.worksheets[-1].append(["L09","历史短摘"])
        w.save(self.file)
        study1=book.restore(self.file)
        self.assertTrue(study1["simulation"])
        self.assertEqual(study1["items"][0]["note"],"原批注")
        self.assertEqual(len(study1["items"][0]["details"]),2)
        self.assertNotEqual(evaluate(study1)[0]["decision"],"推荐")
    def test_partial_swap_keeps_others(self):
        project=study(record(1),record(2),record(3))
        replacement=dict(record(4),points=[2,3,3,3,3],replaces="L001")
        result=merge(project,study(replacement))
        self.assertEqual({d["id"] for d in evaluate(result) if d["decision"]=="推荐"},{"L002","L004"})
        replacement["source"]["authors"]="矛盾"
        self.assertRaises(ValueError,merge,project,study(replacement))
    def test_no_score_on_bad_metadata(self):
        r=record(4)
        r["authors"]=r["source"]["authors"]="未披露"
        self.assertIsNone(evaluate(study(r))[0]["score"])
    def test_reverse_uses_only_evidence_metrics(self):
        book.write(study(record(1)),self.file,reverse=True)
        s=load_workbook(self.file).worksheets[0]
        self.assertEqual(s["D5"].value,"提取观点")
        self.assertNotIn("推荐目标",s["A8"].value)
    def test_zero_records_do_not_create_charts(self):
        book.write(study(),self.file)
        self.assertEqual(len(load_workbook(self.file).worksheets[0]._charts),0)
    def test_lost_attachment(self):
        x=record(1)
        x.pop("abstract")
        x["scope"]="全文"
        r=book.write(study(x),self.file)
        self.assertIsNone(r[0]["score"])
        self.assertEqual(r[0]["scope"],"题录")
    def test_switching_simulation_blocked(self):
        self.assertRaises(ValueError,merge,study(record(1)),{"simulation":False,"items":[]})
    def test_contradictory_doi_disqualifies_both(self):
        x,y=record(1),record(2)
        for d in (x,y):d["source"]["doi"]=d["doi"]="10.0000/fixture"
        self.assertEqual([d["status"] for d in evaluate(study(x,y))],["冲突","冲突"])
    def test_no_duplicate_formal_references_without_topic(self):
        x=record(1)
        r=evaluate({**study(x,dict(x,id="L004")),"topic":""})
        self.assertEqual(sum(d["status"]=="已核验" for d in r),1)
    def test_swap_is_not_allowed_to_break_language_requirement(self):
        old=dict(study(record(1,"英文"),record(2)),min_english=1)
        self.assertRaises(ValueError,merge,old,study(dict(record(3),replaces="L001")))
