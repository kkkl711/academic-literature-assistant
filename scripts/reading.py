"""Bind host-written interpretations to this render's checked source passages."""
import re
from exports import formatted

def order(d):
    bucket={"推荐":0,"备选":1,"不推荐":2,"已替换":3}
    return bucket[d["decision"]],d["rank"] or 0,-(d["score"] or 0),d["id"]

def evidence_index(rows):
    return {f"{d['id']}-{i:02}":(d,c)
            for d in rows if not d.get("replaced_by")
            for i,c in enumerate(d.get("claims",[]),1)}

def jump(title,row):
    return f"#'{title}'!A{row}"

def comparisons(study,index):
    """Fail closed if a cited passage is missing, stale or no longer verified."""
    detail=[]
    focus=""
    targets={}
    lines={ref:i for i,ref in enumerate(index,3)}
    for n,pair in enumerate(study.get("comparisons",[]),1):
        refs=pair.get("refs",[])
        if not isinstance(refs,list) or not all(isinstance(r,str) for r in refs):
            raise ValueError("对读须提供观点编号数组")
        code=f"对读 {n:02}"
        ready=(not pair.get("stale") and len(set(refs))==len(refs)
               and all(isinstance(pair.get(k),str) and pair[k].strip()
                       for k in ("question","finding","boundary","relation"))
               and all(ref in index and index[ref][1]["verified"] and index[ref][1].get("statement") for ref in refs)
               and len({index[ref][0]["id"] for ref in refs})>=2)
        if not ready:
            detail.append([code,"暂缓对读","资料已更新或缺少两篇可定位且经上下文核对的独立文献。请重核相关观点。","证据不足","","","、".join(refs)])
            continue
        if not focus:
            focus=pair["question"]+"  /  "+pair["finding"]
            targets["first"]=len(detail)+3
        detail.append([code,pair["relation"],pair["question"]+"\n"+pair["finding"],"AI 对读","","","、".join(refs)])
        for ref in refs:
            d,c=index[ref]
            link=jump("可引用观点",lines[ref])
            detail.append([(d["id"],link),(ref,link),c["statement"],"原文依据",c["print_display"],
                           c["page_display"],c.get("cell") or c.get("section")])
        detail.append([code,"可比边界",pair["boundary"],"AI 对读","","","不能作为作者原话"])
        if pair.get("next_step"):
            detail.append([code,"建议怎么查",pair["next_step"],"研究建议","","","待研究验证"])
    return detail,focus,targets.get("first")

def example(d,c,available,numbers):
    if not c["verified"]:return ""
    value=c.get("example") or ""
    n=numbers.get(d["id"])
    if not n:return "" if "{ref}" in value else value
    if d["id"] not in available or not formatted(d):return ""
    if re.search(r"\[\d+\]",value) or "{ref}" not in value:return ""
    return value.replace("{ref}",f"[{n}]")
