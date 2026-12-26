"""Local PDF checkpoints. Each source is parsed in a bounded child process."""
import sys, json, os, re, hashlib, subprocess, tempfile, unicodedata
from pathlib import Path

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def readpdf(path):
    from pypdf import PdfReader
    if sys.platform.startswith(("linux","darwin")):
        import resource
        if sys.platform=="linux":
            resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3))
    if path.stat().st_size>150*1024**2: raise ValueError("PDF exceeds limit")
    pdf=PdfReader(path)
    if pdf.is_encrypted or len(pdf.pages)>500: raise ValueError("locked or too many pages")
    pages=[]
    for page in pdf.pages:
        text=page.extract_text() or ""
        pages.append({"text":text[:30000],"clipped":len(text)>30000})
    print(json.dumps(pages,ensure_ascii=True))

def batch(folder,cache,limit=None):
    folder=Path(folder).resolve(strict=True)
    cache=Path(cache)
    cache.mkdir(parents=True,exist_ok=True)
    completed=[]
    count=0
    for p in sorted(folder.iterdir()):
        if not p.is_file() or p.suffix.casefold()!=".pdf" or p.is_symlink() or p.resolve().parent!=folder: continue
        entry={"file":p.name}
        try:
            if p.stat().st_size>150*1024**2: raise ValueError()
            key=digest(p)
            entry["sha256"]=key
            path=cache/(key+".json")
            if path.exists() and not path.is_symlink() and json.loads(path.read_text("utf8")).get("sha256")==key:
                entry["status"]="已缓存"
            elif limit is not None and count>=limit:
                entry["status"]="待处理"
            else:
                count+=1
                child=subprocess.run([sys.executable,"-B","-X","utf8",str(Path(__file__).resolve()),str(p)],
                                     stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=45,check=True)
                pages=json.loads(child.stdout)
                if digest(p)!=key: raise ValueError()
                with tempfile.NamedTemporaryFile("w",dir=cache,delete=False,encoding="utf8") as f:
                    json.dump({"sha256":key,"pages":pages},f,ensure_ascii=False)
                os.replace(f.name,path)
                entry["status"]="已提取" if all(x["text"].strip() for x in pages) and pages else "有空白或图像页"
        except (OSError,ValueError,subprocess.SubprocessError,AttributeError):
            entry["status"]="失败，检查文件或资源限制"
        completed.append(entry)
    with tempfile.NamedTemporaryFile("w",dir=cache,delete=False,encoding="utf8") as f:
        json.dump(completed,f,ensure_ascii=False,indent=2)
    os.replace(f.name,cache/"progress.json")
    return completed

def normalized(s):
    return " ".join(unicodedata.normalize("NFC",s).split())

def inspect_evidence(d,cache):
    pages=[]
    key=d.get("attachment","")
    if cache and re.fullmatch("[a-f0-9]{64}",key or ""):
        file=Path(cache)/(key+".json")
        if file.is_file() and not file.is_symlink():
            record=json.loads(file.read_text("utf8"))
            if record.get("sha256")==key: pages=record["pages"]
    matched_attachment=(d.get("attachment_checked") is True and bool(d.get("attachment_basis")))
    if d.get("scope")=="全文" and (not pages or any(p["clipped"] or not p["text"].strip() for p in pages)):
        d["scope"]="部分正文" if pages else ("摘要" if d.get("abstract") or d.get("abstract_summary") else "题录")
    for c in d.get("claims",[]):
        seq=c.get("page")
        end=c.get("end_page",seq)
        quote=normalized(c.get("quote",""))
        good=type(seq)==int and type(end)==int and 1<=seq<=end<=len(pages)
        part=pages[seq-1:end] if good else []
        excerpts=[normalized(x["text"]) for x in part]
        whole=" ".join(excerpts)
        found=bool(quote and quote in whole and all(excerpts) and
                   (len(excerpts)==1 or (quote not in " ".join(excerpts[:-1]) and quote not in " ".join(excerpts[1:]))))
        ok=found and matched_attachment and d.get("scope") in ("全文","部分正文") and d.get("status")=="已核验"
        c["located"]=found
        visual=bool(re.match(r"^\s*(?:图|表|Table|Figure)\s*\d",str(c.get("section","")),re.I)) or c.get("evidence_type") in ("表格","图像","OCR") or c.get("ocr") is True
        reviewed=not visual or (c.get("visual_checked") is True and bool(c.get("cell") or c.get("section")))
        c["verified"]=ok and reviewed and c.get("kind") in ("直引","转述") and c.get("context_checked") is True
        c["location"]=("已定位" if found else "未定位") if pages else "无可核页文本"
        c["page_display"]=(str(seq) if seq==end else f"{seq}–{end}") if found else ""
        c["print_display"]=str(c.get("printed") or "无印刷页码") if found and c.get("print_checked") is True else "页码未核实"
        c["advice"]="可作引用候选" if c["verified"] else "仅供分析，暂不引用"
        if not reviewed:c["advice"]="待对照图像及位置"
    return d

if __name__=="__main__":
    readpdf(Path(sys.argv[1]))
