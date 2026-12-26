import json, tempfile, unittest
from pathlib import Path
from test_core import record, study, merge
from openpyxl import load_workbook
import book

class ReadingTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.path=self.root/'result.xlsx'
        a,b=record(1),record(2)
        for i,d in enumerate((a,b),1):
            key=str(i)*64
            (self.root/(key+'.json')).write_text(json.dumps(dict(sha256=key,pages=[dict(text="Synthetic phrase",clipped=False)])),'utf8')
            d.update(scope="部分正文",attachment=key,attachment_checked=True,attachment_basis="自制材料",
                     claims=[dict(page=1,kind="转述",statement="模拟观点",quote="Synthetic phrase",
                                  context_checked=True,example="模拟示范",section="方法")])
        self.project=study(a,b)
        self.project["comparisons"]=[dict(question="模拟问题",refs=["L001-01","L002-01"],relation="不可直接比较",
                finding="模拟差异",boundary="不同样本",next_step="分组核对")]
    def render(self,cache=True):
        book.write(self.project,self.path,self.root if cache else None)
        return load_workbook(self.path)
    def test_comparison_links_and_restore(self):
        w=self.render()
        self.assertEqual(len(w.worksheets),5)
        self.assertIn("模拟问题",w.worksheets[0]["A8"].value)
        h=w.worksheets[2]
        links=[c.hyperlink.location for row in h for c in row if c.hyperlink and c.hyperlink.location and "可引用观点" in c.hyperlink.location]
        for cell in ["A3","A4"]:
            self.assertIn("'可引用观点'!"+cell,links)
        self.assertEqual(book.restore(self.path)["comparisons"],self.project["comparisons"])
    def test_missing_cache_hides_conclusion(self):
        w=self.render(False)
        self.assertNotIn("模拟差异",str(list(w.worksheets[2].values)))
        self.assertIn("暂缓",str(list(w.worksheets[2].values)))
    def test_replaced_evidence_invalidates_comparison(self):
        self.project=merge(self.project,study(dict(record(3),replaces="L001")))
        self.assertNotIn("模拟差异",str(list(self.render().worksheets[2].values)))
    def test_revision_with_same_id_cannot_reuse_conclusion(self):
        self.project=merge(self.project,study(dict(self.project["items"][0],update=True)))
        self.assertNotIn("模拟差异",str(list(self.render().worksheets[2].values)))
    def test_cannot_compare_one_paper_twice(self):
        self.project["comparisons"][0]["refs"]=["L001-01"]*2
        self.assertNotIn("模拟差异",str(list(self.render().worksheets[2].values)))
    def test_table_requires_visual_check(self):
        self.project["items"][0]["claims"][0].update(evidence_type="表格",cell="第2行")
        w=self.render()
        self.assertNotIn("模拟示范",str(list(w.worksheets[3].values)[2]))
        self.assertNotIn("模拟差异",str(list(w.worksheets[2].values)))
    def test_visible_order_independent_of_storage_order(self):
        self.project["items"][0]["points"][0]=2
        w=self.render()
        self.assertEqual(w.worksheets[1]["A3"].value,"L002")
        self.assertEqual(book.restore(self.path)["items"][0]["id"],"L001")
    def test_abstract_summary_is_not_an_original(self):
        d=self.project["items"][0]
        d.update(scope="摘要",abstract_summary=d.pop("abstract"))
        w=self.render()
        self.assertIn("摘要摘意",str(list(w.worksheets[2].values)))
        self.assertEqual(w.worksheets[0]["J6"].value,1)
    def test_reference_order(self):
        for i,d in enumerate(self.project['items'],1):
            d.update(citation_no=3-i,citation_checked=True,citation="模拟著录",style="自制")
            d["claims"][0]["example"]="模拟转述{ref}。"
        w=self.render()
        self.assertEqual(w.worksheets[-1]['B3'].value,"[1] 模拟著录")
        self.assertIn("模拟转述[2]。",str(list(w.worksheets[3].values)[2]))
    def test_reserve_does_not_fill_shortfall(self):
        self.project['items'][0]['reserve_reason']="仅作补充"
        w=self.render()
        self.assertEqual(w.worksheets[0]['D6'].value,1)
        self.assertEqual(w.worksheets[1]['C4'].value,"备选")
        self.assertIn("仅作补充",w.worksheets[1]['H4'].value)
    def test_partial_reference_list_suppresses_orphan_examples(self):
        for i,d in enumerate(self.project['items'],1):
            d.update(citation_no=i,citation_checked=True,citation="模拟著录",style="自制")
            d["claims"][0]["example"]="模拟转述{ref}。"
        self.project['items'][0]['adopted']="是"
        book.write(self.project,self.path,self.root,subset="adopted")
        w=load_workbook(self.path)
        self.assertTrue(w.worksheets[3]['D3'].value)
        self.assertFalse(w.worksheets[3]['D4'].value)
        self.assertEqual(w.worksheets[-1].max_row,3)

    def test_reverse_empty_has_no_fictitious_reading_task(self):
        rows=book.write(study(record(1)),self.path,reverse=True)
        self.assertEqual(rows[0]["decision"],"仅查证")
        w=load_workbook(self.path)
        self.assertIn("暂无逐条证据",w.worksheets[0]["A10"].value)
        self.assertEqual(w.worksheets[0]["D6"].value,0)
        self.assertEqual(w.worksheets[-1]["F2"].value,"用途")
    def test_checked_table_prints_and_links(self):
        self.project["items"][0]["claims"][0].update(evidence_type="表格",cell="第2行",visual_checked=True)
        w=self.render()
        self.assertIn("模拟差异",str(list(w.worksheets[2].values)))
        self.assertIn("第2行",w.worksheets[3]["H3"].value)
    def test_long_archive_and_literal_text(self):
        self.project["comparisons"][0]["boundary"]="测试"*3000
        self.project["queries"]=["=2+2"]+["内容"*800]*22
        w=self.render()
        self.assertFalse(any(c.data_type=="f" for sh in w for row in sh for c in row))
        self.assertEqual(book.restore(self.path)["queries"],self.project["queries"])
