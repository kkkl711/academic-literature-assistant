"""One explicit request to the public Crossref API. No automatic searches, redirects or retries."""
import json, argparse, sys
from datetime import date
from pathlib import Path
from urllib.parse import urlencode, quote
from urllib.request import build_opener, HTTPRedirectHandler, Request
sys.path.insert(0,str(Path(__file__).resolve().parent))
from engine import normalize_doi, valid_doi

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*a,**kw): return None

def request_url(query=None,doi=None,rows=25):
    root="https://api.crossref.org/works"
    if bool(query)==bool(doi): raise ValueError("只选一个查询方式")
    if doi:
        if not valid_doi(doi): raise ValueError("DOI 无效")
        if any(part in ("..",".") for part in normalize_doi(doi).split("/")):raise ValueError("DOI 无效")
        return root+"/"+quote(normalize_doi(doi),safe="/")
    if not 1<=rows<=100 or not query.strip() or len(query)>300:
        raise ValueError("关键词或数量超出范围")
    return root+"?"+urlencode({"query.bibliographic":query,"rows":rows})

def parse_item(data):
    authors=[" ".join(str(a.get(k,"")) for k in ("given","family")).strip() or a.get("name","") for a in data.get("author",[])]
    dates=(data.get("issued") or {}).get("date-parts") or [[]]
    return dict(title=(data.get("title") or [""])[0],authors=", ".join(filter(None,authors)),
        year=dates[0][0] if dates[0] else None,venue=(data.get("container-title") or [data.get("publisher","")])[0],
        doi=normalize_doi(data.get("DOI")),volume=data.get("volume",""),issue=data.get("issue",""),
        pages=data.get("page",""),url=data.get("URL",""),checked=date.today().isoformat(),
        notices=data.get("update-to",[]), cited=data.get("is-referenced-by-count"),provider="Crossref")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--query")
    p.add_argument("--doi")
    p.add_argument("--rows",type=int,default=25)
    p.add_argument("--send",action="store_true",help="仅在允许发送该查询时使用")
    a=p.parse_args()
    try:
        url=request_url(a.query,a.doi,a.rows)
        if not a.send: print("预览，未发送",url)
        else:
            req=Request(url,headers={"User-Agent":"AcademicLiteratureAssistant/2.0 (interactive research)"})
            with build_opener(NoRedirect()).open(req,timeout=16) as response:
                raw=response.read(8_000_001)
                if len(raw)>8_000_000: raise ValueError("响应过大")
                m=json.loads(raw)["message"]
                print(json.dumps([parse_item(d) for d in ([m] if a.doi else m["items"])],ensure_ascii=False))
    except (OSError,ValueError,KeyError,TypeError,IndexError,AttributeError) as exc:
        sys.exit("未取得可靠结果，请保留进度并换用允许的来源。"+type(exc).__name__)
