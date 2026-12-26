"""Deterministic checks over host-extracted metadata. Never infer truth from a link."""
import re, unicodedata
from copy import deepcopy
from datetime import date
from urllib.parse import urlsplit, unquote

def norm(value):
    return re.sub(r"[\W_]+","",unicodedata.normalize("NFKC",str(value or "")).casefold())

def normalize_doi(value):
    raw=re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)","",str(value or "").strip(),flags=re.I)
    return unquote(raw).lower().strip()

def valid_doi(value):
    return re.fullmatch(r"10\.\d{4,9}/[^\s?#\\]+",normalize_doi(value)) is not None

def safe_url(url):
    if not isinstance(url,str) or re.search(r'[\s\\\x00-\x1f]',url) or len(url)>2000:
        return False
    try:
        p=urlsplit(url)
        host=(p.hostname or "").rstrip(".")
        if p.scheme not in ("https","http") or p.username is not None or p.password is not None or p.port not in (None,80,443):
            return False
        if not re.fullmatch(r"[\w.-]+\.[a-zA-Z]{2,}",host) or host.endswith((".local",".internal",".localhost")):
            return False
        if p.path.strip("/").lower() in ("","search","home","index.html") or host in ("scholar.google.com","www.google.com","www.bing.com"):
            return False
        return True
    except ValueError:
        return False

def identity(d):
    return tuple(norm(d.get(k)) for k in ("title","authors","year"))

def verify(d,sim):
    s=d.get("source") or {}
    url=s.get("url","")
    if not safe_url(url):
        return "待核验","缺少具体来源页面"
    host=urlsplit(url).hostname.lower().rstrip(".")
    fake=any(host==h or host.endswith("."+h) for h in ("example.com","example.net","example.org","invalid","test"))
    if fake!=sim:
        return "待核验","模拟与正式来源必须隔离"
    if s.get("retracted") or d.get("retracted"):
        return "冲突","存在撤稿标记"
    try:
        if date.fromisoformat(s.get("checked",""))>date.today():
            raise ValueError
    except (ValueError,TypeError):
        return "待核验","缺少有效查询日期"
    missing=[]
    for k,label in zip(("title","authors","year","venue","doi","volume","issue","pages"),
                       ("题名","作者","年份","来源","DOI","卷","期","页码")):
        f=normalize_doi if k=="doi" else norm
        left,right=f(d.get(k)),f(s.get(k))
        if left in ("未知","未披露","未核实","佚名","不详","暂无","无","none","na","unknown"):
            return "待核验",label+"信息不足"
        if k=="doi" and (left or right) and (not valid_doi(left or right) or (host in ("doi.org","dx.doi.org") and normalize_doi(url)!=(left or right))):
            return "冲突","DOI 与链接或格式不符"
        if k=="pages":
            left,right=[re.sub(r"\s+","",str(item.get(k) or "")).replace("–","-").replace("—","-") for item in (d,s)]
        if left and right and left!=right:
            return "冲突",label+"不一致"
        if (k in ("title","authors","year","venue") or left or right) and not (left and right):
            missing.append(label)
    if not re.fullmatch(r"\d{4}",str(d.get("year",""))) or not all(identity(d)):
        return "待核验","缺少基本题录"
    if host in ("doi.org","dx.doi.org") and not d.get("doi"):
        missing.append("DOI")
    if missing:
        return "待核验","缺少共同核对的"+"、".join(missing)
    return "已核验","所录来源字段一致"

def same(x,y):
    a,b=normalize_doi(x.get("doi")),normalize_doi(y.get("doi"))
    return bool((a and a==b) or (all(identity(x)) and identity(x)==identity(y)))

def collision(x,y):
    if not same(x,y): return False
    for field in ("title","authors","year","venue","doi"):
        fn=normalize_doi if field=="doi" else norm
        a,b=fn(x.get(field)),fn(y.get(field))
        if a and b and a!=b:return True
    return False

def merge(old,patch):
    if old.get("simulation",False)!=patch.get("simulation",False):
        raise ValueError("模拟与研究记录不能合并")
    result=deepcopy(old)
    if patch.get("topic") and old.get("topic")!=patch["topic"]:
        raise ValueError("不同课题不能沿用评分")
    known={d["id"]:d for d in result["items"]}
    prior=evaluate(old)
    fixed={d["id"] for d in prior if d["decision"]=="推荐"}
    changes={}
    changed_ids=set()
    if len(known)!=len(result["items"]):
        raise ValueError("旧库编号重复")
    for raw in patch.get("items",[]):
        d=deepcopy(raw)
        key=d.get("id")
        replace=d.pop("replaces",None)
        if replace and (replace not in known or known[replace].get("replaced_by") or key in known):
            raise ValueError("替换必须指向唯一旧条目并使用新编号")
        candidates=[item for item in known.values() if same(item,d)]
        for existing in candidates:
            if collision(existing,d):
                raise ValueError("疑似重复但题录冲突，请分开核对")
        if len(candidates)>1 or (replace and candidates):
            raise ValueError("重复记录不可用于替换")
        if key in known and (not candidates or candidates[0]["id"]!=key):
            raise ValueError("旧编号与新文献不符")
        if candidates:
            x=candidates[0]
            if d.get("update"):
                d["id"]=x["id"]
                changed_ids.add(x["id"])
                for k in ("note","adopted","replaced_by","replaces","comment"):
                    if k in x:
                        d[k]=x[k]
                x.clear()  # Updates are full records. Do not inherit old evidence or citation flags.
                x.update(d)
            continue
        if not key:
            num=max([int(i[1:]) for i in known if re.fullmatch("L[0-9]+",i)]+[0])+1
            key=d["id"]=f"L{num:03d}"
        if replace:
            known[replace]["replaced_by"]=key
            d["replaces"]=replace
            changes[replace]=key
        known[key]=d
        result["items"].append(d)
    if "comparisons" in patch:
        result["comparisons"]=deepcopy(patch["comparisons"])
    else:
        for pair in result.get("comparisons",[]):
            if any(ref.rpartition("-")[0] in changed_ids|changes.keys() for ref in pair.get("refs",[])):
                pair["stale"]=True
    if changes or changed_ids:
        result.pop("summary",None)
    if changes:
        result["pinned"]=sorted((fixed-changes.keys())|{changes[i] for i in fixed if i in changes})
        after=evaluate(result)
        selected={d["id"] for d in after if d["decision"]=="推荐"}
        english=lambda records:sum(d["decision"]=="推荐" and d.get("language")=="英文" for d in records)
        if english(after)<min(english(prior),old.get("min_english",0)):
            raise ValueError("替换将破坏已满足的英文数量要求")
        if not set(result["pinned"])<=selected:
            raise ValueError("指定替换与资格或原清单冲突，未自动改选其他文献")
    return result

def evaluate(study):
    sim=study.get("simulation",False)
    if type(sim) is not bool: raise ValueError("simulation 应为布尔值")
    target=study.get("target",25)
    minimum=study.get("min_english",0)
    if type(target)!=int or type(minimum)!=int or not 0<=minimum<=target<=5000:
        raise ValueError("请检查推荐数和外文要求")
    rows=deepcopy(study["items"])
    seen=set()
    grouped={}
    collisions=set()
    for d in rows:
        if d.get("replaced_by"):continue
        for match_key in (normalize_doi(d.get("doi")),identity(d) if all(identity(d)) else None):
            if not match_key: continue
            records=grouped.setdefault(match_key,[])
            for other in records:
                if collision(d,other):collisions.update([d["id"],other["id"]])
            records.append(d)
    for i,d in enumerate(rows):
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,50}",d["id"]) or d["id"] in seen:
            raise ValueError("编号非法或重复")
        seen.add(d["id"])
        d["status"],d["audit"]=verify(d,sim)
        if d["id"] in collisions:
            d.update(status="冲突",audit="同一 DOI 或题录在库内存在不同记录，请核对版本")
        d.update(grade="待评估",score=None,priority="待评估",decision="不推荐",why="",rank=None)
        if any(same(x,d) and x["status"]=="已核验" and not x.get("replaced_by") for x in rows[:i]) and d["status"]=="已核验":
            d.update(status="重复",why="同一文献只计一次")
            continue
        if not study.get("topic") or not str(study["topic"]).strip():
            d["why"]="缺少课题"
            continue
        if d.get("replaced_by"):
            d.update(decision="已替换",why="替换为 "+d["replaced_by"])
            continue
        pts=d.get("points")
        if pts is not None and (not isinstance(pts,list) or len(pts)!=5 or any(type(n)!=int or not 0<=n<=4 for n in pts)):
            raise ValueError(d["id"]+" 五项分值须为 0–4 的整数")
        if pts and d.get("reason") and d.get("scope") in ("摘要","部分正文","全文") and (d.get("scope")!="摘要" or d.get("abstract") or d.get("abstract_summary")):
            d["grade"]="EDCBA"[pts[0]]
            if d["status"]=="已核验":
                d["score"]=round(sum(w*n/4 for w,n in zip([40,25,15,10,10],pts)),1)
        if d["status"]!="已核验": d["why"]=d["audit"]
        elif d["score"] is None: d["why"]="缺少评分依据或可读材料"
        elif (study.get("from_year") and int(d["year"])<int(study["from_year"])) or (study.get("to_year") and int(d["year"])>int(study["to_year"])):
            d["why"]="不在要求年限内"
        elif study.get("kinds") and d.get("kind") not in study["kinds"]: d["why"]="类型不符合要求"
        elif d.get("exclude"): d["why"]=str(d["exclude"])
        elif d["grade"] in ("D","E"): d["why"]="与课题关联不足"
        elif d.get("reserve_reason"):
            d.update(decision="备选",priority="一般参考",why=str(d["reserve_reason"]))
        else:
            d.update(decision="备选",priority="一般参考",why="名额有限，保留作替补")
        if d["status"]!="已核验":d["score"]=None
    pool=[d for d in rows if d["decision"]=="备选" and not d.get("reserve_reason")]
    chosen=set()
    pins=set(study.get("pinned",[]))
    locked=[d for d in pool if d["id"] in pins]
    if len(locked)>target:raise ValueError("固定记录超过目标")
    for d in locked:
        d.update(decision="推荐",why="按局部替换要求保留")
        if d.get("group"):chosen.add(d["group"])
        pool.remove(d)
    minimum=max(0,minimum-sum(d.get("language")=="英文" for d in locked))
    for index in range(target-len(locked)):
        if not pool: break
        eng=[d for d in pool if d.get("language")=="英文"]
        options=eng if index<minimum and eng else pool
        pick=min(options,key=lambda d:(bool(d.get("group") and d["group"] in chosen),-d["score"],d["id"]))
        pick.update(decision="推荐",why=("满足英文最低数量" if index<minimum and eng else "按主题覆盖和分数入选"))
        if pick.get("group"): chosen.add(pick["group"])
        pool.remove(pick)
    for i,d in enumerate(sorted((x for x in rows if x["decision"]=="推荐"),key=lambda x:(-x["score"],x["id"])),1):
        d["rank"]=i
        d["priority"]="核心精读" if d["grade"]=="A" and d["score"]>=80 else ("重点阅读" if d["grade"] in ("A","B") else "一般参考")
    for d in pool:
        if d.get("group") in chosen:
            d["why"]="同主题已有入选文献"
    return rows
