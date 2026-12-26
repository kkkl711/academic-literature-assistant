"""Export citation data only after source and eligibility checks."""
from pathlib import Path
import csv, re, zipfile
from xml.sax.saxutils import escape

def text(value):
    return " ".join(str(value or "").split())

def formatted(d):
    return text(d.get("citation","")) if d["status"]=="已核验" and d.get("citation_checked") is True and d.get("style") else ""

def numbered(rows):
    numbers={}
    for d in rows:
        n=d.get("citation_no")
        if n is None:continue
        if type(n)!=int or n<1 or n in numbers.values():
            raise ValueError("参考文献序号须为不重复的正整数")
        if re.match(r"^\s*\[\d+\]",d.get("citation","")):
            raise ValueError("已提供 citation_no，著录文本请去掉开头序号")
        numbers[d["id"]]=n
    return numbers

def refs(rows,subset):
    return [d for d in rows if d["status"]=="已核验" and d["decision"]!="已替换" and
            (subset=="all" or (subset=="recommended" and d["decision"]=="推荐") or
             (subset=="adopted" and d.get("adopted")=="是"))]

def render_docx(path,lines,prefs):
    # Simple WordprocessingML, supports the bibliography paragraph properties only.
    font=escape(str(prefs.get("font","宋体")), {'"':"&quot;"})
    size=int(float(prefs.get("size_pt",12))*2)
    hanging=int(float(prefs.get("hanging_pt",21))*20)
    spacing=int(float(prefs.get("spacing",1.5))*240)
    if not (12<=size<=100 and 0<=hanging<=5000 and 120<=spacing<=1200): raise ValueError("字号、缩进或行距不合理")
    body=[]
    for line in lines:
        body.append(f'<w:p><w:pPr><w:spacing w:line="{spacing}" w:lineRule="auto"/><w:ind w:left="{hanging}" w:hanging="{hanging}"/></w:pPr><w:r><w:rPr><w:rFonts w:ascii="{font}" w:eastAsia="{font}" w:hAnsi="{font}"/><w:sz w:val="{size}"/></w:rPr><w:t>{escape(line)}</w:t></w:r></w:p>')
    with zipfile.ZipFile(path,"x",zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr("_rels/.rels",'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml",'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'+"".join(body)+'</w:body></w:document>')

def export(path,rows,subset,prefs):
    path=Path(path)
    selected=refs(rows,subset)
    ext=path.suffix.lower()
    if not selected: raise ValueError("所选范围没有可导出的已核验条目")
    if ext==".docx":
        if any(not formatted(x) for x in selected): raise ValueError("请先按目标规范生成并核对每一条 citation")
        nums=numbered(selected)
        selected.sort(key=lambda x:nums.get(x['id'],float('inf')))
        lines=[(f"[{nums[x['id']]}] " if x['id'] in nums else "")+formatted(x) for x in selected]
        return render_docx(path,lines,prefs)
    if ext==".csv":
        with path.open("x",newline="",encoding="utf-8-sig") as f:
            writer=csv.writer(f)
            keys="id title authors year venue volume issue pages doi grade score decision why note".split()
            writer.writerow(keys)
            for d in selected:
                fields=[text(d.get(k)) for k in keys]
                writer.writerow([("'"+s if s[:1] in ("=","-","+","@") else s) for s in fields])
        return
    if ext not in (".ris",".bib"): raise ValueError("选择 xlsx/ris/bib/csv/docx")
    with path.open("x",encoding="utf8",newline="\n") as f:
        for d in selected:
            authors=[text(s) for s in (d.get("author_list") or [d["authors"]])]
            k=d.get("kind","")
            if ext==".ris":
                ty={"J":"JOUR","M":"BOOK","D":"THES","R":"RPRT","C":"CPAPER"}.get(k,"GEN")
                f.write(f"TY  - {ty}\n")
                for a in authors: f.write("AU  - "+a+"\n")
                entries=[("TI","title"),("PY","year"),("JO" if k=="J" else "PB","venue"),("DO","doi"),("VL","volume"),("IS","issue")]
                for tag,key in entries:
                    if d.get(key): f.write(f"{tag}  - {text(d[key])}\n")
                if d.get("pages"):
                    pages=re.split("[-–—]",text(d["pages"]),maxsplit=1)
                    f.write("SP  - "+pages[0]+"\n")
                    if len(pages)>1:f.write("EP  - "+pages[1]+"\n")
                f.write("UR  - "+d["source"]["url"]+"\nER  - \n\n")
            else:
                ty={"J":"article","M":"book","D":"misc","R":"techreport","C":"inproceedings"}.get(k,"misc")
                f.write("@"+ty+"{"+d["id"]+",\n")
                fields={"author":" and ".join(authors),"title":d["title"],"year":d["year"],
                        {"J":"journal","C":"booktitle","R":"institution"}.get(k,"publisher"):d["venue"],
                        "volume":d.get("volume"),"number":d.get("issue"),"pages":d.get("pages"),"doi":d.get("doi"),"url":d["source"]["url"]}
                for name,value in fields.items():
                    if not value:continue
                    s=re.sub(r"([#$%&_{}])",r"\\\1",text(value).replace("\\"," ").replace("^"," ").replace("~"," "))
                    f.write("  "+name+" = {"+s+"},\n")
                f.write("}\n\n")
