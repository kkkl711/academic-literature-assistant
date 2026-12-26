import sys, unittest, tempfile
from pathlib import Path
from test_core import record, study, evaluate, merge
import zipfile,shutil
from xml.etree import ElementTree
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject,DictionaryObject,NameObject
from openpyxl import load_workbook
from openpyxl.comments import Comment
from pages import batch, inspect_evidence
import book, exports

def sample(p,index):
    w=PdfWriter()
    font=DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})
    for text in [f"Illustrative test {index} - not published","Hints were optional. Printed page 11"]:
        page=w.add_blank_page(width=500,height=600)
        page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):font})})
        stream=DecodedStreamObject()
        stream.set_data(f"BT /F1 14 Tf 30 410 Td ({text}) Tj ET".encode("ascii"))
        page[NameObject('/Contents')]=w._add_object(stream)
    w.write(p)

class FlowTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir=Path(tmp.name)
        self.cache=self.dir/"cache"
        self.pdf=self.dir/"pdf"
        self.pdf.mkdir()
    def test_25_interrupted_then_replace_3(self):
        for i in range(25):sample(self.pdf/f"{i+1:02}.pdf",i)
        first=batch(self.pdf,self.cache,10)
        self.assertEqual(sum(i["status"]=="待处理" for i in first),15)
        second=batch(self.pdf,self.cache)
        self.assertEqual(sum(i["status"]=="已缓存" for i in second),10)
        self.assertEqual(sum(i["status"]=="已提取" for i in second),15)
        items=[]
        for i,x in enumerate(second,1):
            items.append(dict(record(i),file=x["file"],attachment=x["sha256"],attachment_checked=True,
                     attachment_basis="自制文件编号一致",scope="全文",note=f"自制批注{i}",claims=[
                     dict(kind="直引",statement="示例",quote="Hints were optional.",page=2,context_checked=True,example="示例"),
                     dict(kind="直引",quote="absent line",page=2,example="不要显示"),
                     dict(kind="直引",quote="Hints were optional.",page=1,example="不要显示")]))
        prev=self.dir/"first.xlsx"
        data=study(*items)
        data.update(target=25)
        rows=book.write(data,prev,self.cache)
        self.assertTrue(all([c["verified"] for c in x["claims"]]==[True,False,False] for x in rows))
        w=load_workbook(prev)
        w.worksheets[1]["P4"].comment=Comment("旧批注","测试")
        w.worksheets[1]["P5"]="修改过"
        w.worksheets[1]["Q5"]="是"
        w.save(prev)
        old=book.restore(prev)
        patch=study(*[dict(record(i+25),replaces=f"L{i:03}") for i in (1,8,17)])
        new=merge(old,patch)
        updated=self.dir/"updated.xlsx"
        res=book.write(new,updated,self.cache)
        self.assertEqual(len(res),28)
        self.assertEqual(sum(x["decision"]=="推荐" for x in res),25)
        after=book.restore(updated)
        for before,now in zip(old["items"],after["items"]):
            if before["id"] not in {"L001","L008","L017"}:self.assertEqual(before,now)
        self.assertEqual(after["items"][1]["comment"],"旧批注")
        self.assertEqual(after["items"][2]["note"],"修改过")
        self.assertEqual(after["items"][2]["adopted"],"是")
        self.assertEqual(len(load_workbook(updated).worksheets[0]._charts),4)
    def test_no_cache_no_quote(self):
        d=dict(record(1),scope="全文",claims=[dict(page=2,quote="不可用",example="不能复制")])
        path=self.dir/"q.xlsx"
        book.write(study(d),path,reverse=True)
        w=load_workbook(path)
        self.assertEqual(len(w.worksheets),3)
        self.assertFalse(w.worksheets[1]["E3"].value or w.worksheets[1]["H3"].value)
    def test_literal_and_link(self):
        bad=dict(record(1),note="=2+3",summary="=1+1")
        bad["source"]["url"]="file:///x"
        path=self.dir/"sample.xlsx"
        book.write(study(bad),path)
        w=load_workbook(path)
        self.assertEqual(w.worksheets[1]["P3"].data_type,"s")
        self.assertIsNone(w.worksheets[1]["B3"].hyperlink)
        self.assertEqual(w.worksheets[-1].max_row,3)
        self.assertIn("当前没有",w.worksheets[-1]["A3"].value)
        self.assertRaises(ValueError,book.write,study(bad),path)
    def test_formats(self):
        rows=evaluate(study(dict(record(1),style="自制",citation_checked=True,citation="模拟测试，不引用",note="=1")))
        for ext in ("ris","bib","csv","docx"):
            out=self.dir/("sample."+ext)
            exports.export(out,rows,"all",{})
            if ext=="docx":
                with zipfile.ZipFile(out) as z:
                    ElementTree.fromstring(z.read("word/document.xml"))
            else:
                content=out.read_text("utf-8-sig")
                self.assertIn("模拟",content)
                if ext=="csv":self.assertIn("'=1",content)
    def test_unrelated_project(self):
        self.assertRaises(ValueError,merge,study(record(1)),{"topic":"其他","simulation":True,"items":[]})
    def test_partial_and_damaged(self):
        sample(self.pdf/"1.pdf",1)
        (self.pdf/"2.pdf").write_bytes(b"bad")
        good,bad=batch(self.pdf,self.cache)
        self.assertIn("失败",bad["status"])
        d=record(1)
        d.update(attachment=good["sha256"],claims=[dict(page=2,kind="直引",quote="Hints were optional.",context_checked=True)])
        claim=inspect_evidence(evaluate(study(d))[0],self.cache)["claims"][0]
        self.assertTrue(claim["located"])
        self.assertFalse(claim["verified"])
    def test_empty(self):
        f=self.dir/"empty.xlsx"
        book.write(study(),f)
        self.assertEqual(book.restore(f)["items"],[])
