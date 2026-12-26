"""Workbook writer and reader. Workbook data is untrusted, never execute formulas or embedded links."""
import json, math, re, zipfile
from copy import deepcopy
from pathlib import Path
from collections import Counter
from openpyxl import Workbook,load_workbook
from openpyxl.chart import BarChart,Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.styles import PatternFill,Font,Alignment,Border,Side
from openpyxl.comments import Comment
from openpyxl.worksheet.hyperlink import Hyperlink
from openpyxl.utils import get_column_letter as col
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from engine import evaluate,safe_url
from pages import inspect_evidence
from exports import refs,formatted,numbered
from reading import order,evidence_index,comparisons,jump,example
from openpyxl.worksheet.datavalidation import DataValidation

NAVY="132E4A"
BLUE="215887"
TEAL="086B6E"
MUTE="526D83"
LIGHT="E7F1F7"
SHEETS=["研究概览","文献总览与筛选","文献详细分析","可引用观点","参考文献"]
KEY="ALA2_RECORD"
def put(ws,r,c,value,bg="FFFFFF",fg=NAVY,size=10,bold=False,align="left",link=None):
    if isinstance(value,str):
        value=ILLEGAL_CHARACTERS_RE.sub("",value)
        if len(value)>32000:raise ValueError(f"{ws.title} 第 {r} 行内容太长，请拆分")
    x=ws.cell(r,c,value)
    if isinstance(value,str):x.data_type="s"
    x.fill=PatternFill("solid",fgColor=bg)
    x.alignment=Alignment(vertical="center",horizontal=align,wrap_text=True,indent=int(align=="left"))
    x.font=Font(name="Microsoft YaHei",size=size,bold=bold,color=fg,underline="single" if link else None)
    if link:
        if link.startswith("#"):
            x.hyperlink=Hyperlink(ref=x.coordinate,location=link[1:],display=str(value))
        elif safe_url(link):
            x.hyperlink=link
    return x

def band(s,r,a,b,*args,**kw):
    if b>a:s.merge_cells(start_row=r,end_row=r,start_column=a,end_column=b)
    return put(s,r,a,*args,**kw)

def base(w,title):
    s=w.create_sheet(title)
    s.sheet_view.showGridLines=False
    s.sheet_view.zoomScale=85
    s.sheet_properties.pageSetUpPr.fitToPage=True
    s.page_setup.orientation="landscape"
    s.page_setup.fitToWidth=1
    s.page_setup.fitToHeight=0
    s.sheet_properties.tabColor=TEAL if title in (SHEETS[0],SHEETS[3]) else BLUE
    return s

def table(w,title,labels,widths,rows,sim,freeze="B3"):
    s=base(w,title)
    s.freeze_panes=freeze
    s.print_title_rows="1:2"
    s.row_dimensions[1].height=34
    s.row_dimensions[2].height=32
    prefix="模拟样本 · 不可用于真实引用   /   " if sim else "ALA   /   "
    band(s,1,1,min(6,len(labels)),prefix+title,NAVY,"FFFFFF",14,True,link="#'"+w.worksheets[0].title+"'!A1")
    for j,(lab,width) in enumerate(zip(labels,widths,strict=True),1):
        s.column_dimensions[col(j)].width=width
        put(s,2,j,lab,BLUE,"FFFFFF",10,True,"center")
    for i,values in enumerate(rows,3):
        lines=1
        for j,(value,width) in enumerate(zip(values,widths,strict=True),1):
            link=None
            if isinstance(value,tuple):value,link=value
            bg="F1F6FA" if i%2==0 else "FFFFFF"
            color=BLUE if link else NAVY
            if value in ["推荐","已核验","已定位","核心精读","可作引用候选"]:
                bg,color="DBF1E9","075D50"
            if value in ["待核验","冲突","未定位","页码未核实","不推荐"]:
                bg,color="FFF0DA","85440C"
            put(s,i,j,value,bg,color,10,bool(link),link=link)
            t=str(value or "")
            lines=max(lines,sum(max(1,math.ceil(sum(2 if ord(c)>127 else 1 for c in part)/(width-4))) for part in t.split("\n")))
        s.row_dimensions[i].height=min(400,max(42,18+18*lines))
    if not rows:
        band(s,3,1,min(5,len(labels)),"当前没有符合条件的条目。",LIGHT,MUTE)
        s.row_dimensions[3].height=34
    s.auto_filter.ref="A2:"+col(len(labels))+str(max(2,len(rows)+2))
    return s

def overview(w,study,rows,reverse,focus="",first=None,links=None):
    sim=study.get("simulation")
    ok=[d for d in rows if d["status"]=="已核验" and d["decision"]!="已替换"]
    picks=sorted((d for d in ok if d["decision"]=="推荐"),key=lambda x:x["rank"])
    priority=sum(d["priority"]=="核心精读" for d in picks)
    abstracts=sum(d.get("scope")=="摘要" for d in picks)
    link_map=links or {}
    s=base(w,"论点与证据概览" if reverse else SHEETS[0])
    s.page_setup.orientation="landscape" if reverse else "portrait"
    s.page_setup.fitToHeight=1
    s.page_setup.paperSize=s.PAPERSIZE_A4
    s.print_options.horizontalCentered=True
    s.page_margins.top=s.page_margins.bottom=0.35
    s.page_margins.left=s.page_margins.right=0.3
    for i in range(1,13):s.column_dimensions[col(i)].width=12
    s.freeze_panes="A4"
    for r in range(1,47):s.row_dimensions[r].height=19
    s.row_dimensions[1].height=38
    s.row_dimensions[2].height=36
    band(s,1,1,12,("模拟演练  /  非真实学术成果     " if sim else "ALA    /    ")+s.title,NAVY,"FFFFFF",18,True)
    band(s,2,1,12,study.get("topic") or "尚未设置课题",LIGHT,NAVY,13,True)
    links=SHEETS[3:] if reverse else SHEETS[1:]
    step=12//len(links)
    for j,label in enumerate(links):
        band(s,3,j*step+1,(j+1)*step,label+"  ↗",BLUE,"FFFFFF",10,True,"center",link="#'"+label+"'!A1")
    if reverse:
        evidence=[(d,c) for d in rows if not d.get("replaced_by") for c in d.get("claims",[])]
        for i,(label,num) in enumerate([("涉及材料",sum(not x.get("replaced_by") for x in rows)),("提取观点",len(evidence)),("短摘已定位",sum(c["located"] for _,c in evidence)),("引用候选",sum(c["verified"] for _,c in evidence))]):
            a=i*3+1
            bg=LIGHT if i%2==0 else "E5F4F1"
            band(s,5,a,a+2,label,bg,MUTE,10,True,"center")
            band(s,6,a,a+2,num,bg,NAVY,20,True,"center")
        s.row_dimensions[6].height=37
        message=study.get("verdict") or (study.get("summary") if evidence else None)
        band(s,8,1,12,message or ("未录入针对该论点的证据。请先核对原文、适用条件及相反证据。" if not evidence else "请按证据范围判断论点，找到原句不代表论点成立。"),LIGHT,NAVY,12,True)
        s.row_dimensions[8].height=58
        if not evidence:
            materials=[d for d in rows if not d.get("replaced_by")]
            band(s,10,1,12,"可查材料    /    暂无逐条证据，题录与摘要不能替代正文查证",NAVY,"FFFFFF",11,True)
            for i,d in enumerate(materials[:12],11):
                s.row_dimensions[i].height=45
                band(s,i,1,2,d["id"],LIGHT,BLUE,10,True,"center",link=d["source"]["url"] if not sim and d["status"]=="已核验" else None)
                band(s,i,3,4,d.get("scope") or "未读",LIGHT,TEAL,10,True,"center")
                band(s,i,5,10,(d.get("summary") or d.get("abstract_summary") or d["title"])[:75],"F4F7FA",NAVY)
                band(s,i,11,12,d["status"],LIGHT,MUTE,10,False,"center")
            s.print_area="A1:L"+str(min(12,len(materials))+12)
            return
        band(s,10,1,12,"逐条证据    /    点编号查看依据、定位状态和适用限制",NAVY,"FFFFFF",11,True)
        for i,(d,c) in enumerate(evidence[:12],11):
            s.row_dimensions[i].height=45
            band(s,i,1,2,d["id"]+"  ↗",LIGHT,BLUE,10,True,"center",link=f"#'可引用观点'!A{i-8}")
            band(s,i,3,4,c.get("relation") or "证据不足","E5F4F1",TEAL,10,True,"center")
            band(s,i,5,10,(c.get("statement") or "")[:84],"F4F7FA",NAVY)
            band(s,i,11,12,c["advice"],LIGHT,MUTE,10,False,"center")
        line=min(12,len(evidence))+12
        band(s,line,1,12,"这里只展示前 12 条。全部证据和限制见可引用观点。" if len(evidence)>12 else "无可核对的资料时不能断言论点成立。",LIGHT,MUTE)
        s.print_area="A1:L"+str(line+1)
        return
    for i,(label,num) in enumerate([("题录已核验",len(ok)),("推荐阅读",len(picks)),("核心精读",priority),("入选中仅据摘要",abstracts)]):
        a=i*3+1
        bg=LIGHT if i%2==0 else "E5F4F1"
        band(s,5,a,a+2,label,bg,MUTE,10,True,"center")
        band(s,6,a,a+2,num,bg,NAVY if i%2==0 else TEAL,21,True,"center")
    s.row_dimensions[6].height=38
    gap=max(0,study.get("target",25)-len(picks))
    eng=max(0,study.get("min_english",0)-sum(d.get("language")=="英文" for d in picks))
    line=f"距推荐目标还缺 {gap} 篇。" if gap else "已达到推荐目标。"
    if eng:line+=f"英文文献还缺 {eng} 篇。"
    if sim:line="模拟统计，仅供测试。"+line
    message=focus.replace("  /  ","\n",1) or ("对读证据待补，详见文献详细分析。" if study.get("comparisons") else study.get("summary",""))
    if len(message)>98:message=message[:96]+"…"
    band(s,8,1,12,line+"  "+message,"F4F7FA",NAVY,11,link=jump(SHEETS[2],first) if first else None)
    if first:s["A8"].font=Font(name="Microsoft YaHei",size=11,color=NAVY,bold=True)
    s.row_dimensions[8].height=62
    band(s,10,1,12,"建议先读    /    点编号查看证据或分析，点题名查看来源",NAVY,"FFFFFF",11,True)
    if not picks:band(s,11,1,12,"暂无符合条件的推荐。请查看题录和核验依据。",LIGHT,MUTE)
    for i,d in enumerate(picks[:4],11):
        s.row_dimensions[i].height=48
        band(s,i,1,2,d["id"]+"   "+d["grade"]+"  "+str(d["score"]),LIGHT,TEAL,10,True,"center",link=link_map.get(d["id"]))
        title=d.get("translated_title") or d["title"]
        reason=d.get("reading_tip") or d["reason"]
        band(s,i,3,7,title if len(title)<=52 else title[:51]+"…","F4F7FA",NAVY,10,True,link=None if sim else d["source"]["url"])
        band(s,i,8,12,reason if len(reason)<=52 else reason[:51]+"…","F4F7FA",MUTE)
    if ok:
        for idx,(key,title) in enumerate([("grade","课题相关性"),("language","文献语言"),("year","发表年份"),("kind","文献类型")]):
            data=Counter(str(d.get(key) or "未知") for d in ok)
            if key=="year" and len(data)>8:
                years=sorted(data)
                old=years[:-7]
                data={"≤"+old[-1]:sum(data[y] for y in old),**{y:data[y] for y in years[-7:]}}
            if key=="kind":
                data={dict(J="期刊",M="专著",D="学位论文",R="报告",C="会议").get(k,k):v for k,v in data.items()}
            c=1+idx*3
            put(s,46,c,title,BLUE,"FFFFFF",10,True)
            put(s,46,c+1,"篇数",BLUE,"FFFFFF",10,True)
            for pos,(keyname,v) in enumerate(sorted(data.items(),key=lambda kv:(not kv[0].startswith('≤'),kv[0])),47):
                put(s,pos,c,keyname,LIGHT)
                put(s,pos,c+1,v,LIGHT)
            chart=BarChart()
            chart.type="col"
            chart.title=title
            chart.title.overlay=False
            chart.y_axis.majorGridlines=None
            chart.x_axis.delete=False
            chart.y_axis.delete=False
            chart.dataLabels=DataLabelList()
            chart.dataLabels.showVal=True
            chart.dataLabels.showLegendKey=False
            chart.dataLabels.showCatName=False
            chart.dataLabels.showSerName=False
            chart.dataLabels.showPercent=False
            chart.dataLabels.showBubbleSize=False
            chart.dataLabels.dLblPos="outEnd"
            chart.y_axis.scaling.max=max(data.values())+max(1,math.ceil(max(data.values())/4))
            chart.legend=None
            chart.height=6.5
            chart.width=13.3
            chart.y_axis.scaling.min=0
            chart.y_axis.majorUnit=max(1,math.ceil(max(data.values())/4))
            chart.add_data(Reference(s,min_col=c+1,min_row=47,max_row=46+len(data)))
            chart.set_categories(Reference(s,min_col=c,min_row=47,max_row=46+len(data)))
            chart.series[0].graphicalProperties.solidFill=TEAL if idx%2 else BLUE
            s.add_chart(chart,["A16","G16","A28","G28"][idx])
    scopes=Counter(d.get("scope") for d in picks)
    lang=Counter(d.get("language") or "未标注" for d in picks)
    nums="  ·  ".join(f"{k} {v}" for k,v in lang.items())
    band(s,40,1,12,f"入选范围    /    {nums}     ｜    全文 {scopes['全文']}    部分正文 {scopes['部分正文']}    摘要 {abstracts}",LIGHT,NAVY)
    count=sum(c["verified"] for _,c in evidence_index(rows).values())
    band(s,42,1,12,f"引用候选 {count} 条    /    推荐不等于已引用。点击查看原文位置与限制。","FFFFFF",BLUE,10,True,link=jump(SHEETS[3],1))
    if study.get("comparisons"):
        band(s,43,1,12,"查看文献对读、可比边界和建议   ↗",LIGHT,BLUE,10,True,"center",link=jump(SHEETS[2],3))
    if ok:
        line=48+max(len(set(d.get(k) for d in ok)) for k in ("grade","language","year","kind"))
        if study.get("queries"):
            band(s,41,1,12,"查看评分依据与补充检索式    ↗","FFFFFF",BLUE,10,True,"center",link=jump(SHEETS[0],line))
        band(s,line,1,12,"阅读分数    /    主题相关 40%    来源质量 25%    证据贡献 15%    时效适用 10%    内容互补 10%",LIGHT,NAVY)
        for pos,query in enumerate(study.get("queries",[]),line+1):
            band(s,pos,1,12,query,"F4F7FA",NAVY)
            s.row_dimensions[pos].height=46
    s.print_area="A1:L43"

def display_quote(c):
    if not c["located"]:return ""
    # Discard layout spacing between Chinese characters, never rewrite the stored source.
    return re.sub(r"(?<=[一-龥，。、]) +(?=[一-龥，。、])","",c["quote"])

def archive(sheet,i,data):
    for offset in range(0,len(data),28000):
        c=27+offset//28000
        put(sheet,2,c,KEY+str(c-27))
        put(sheet,i,c,data[offset:offset+28000])
        sheet.column_dimensions[col(c)].hidden=True

def write(study,path,cache=None,reverse=False,subset="all"):
    sim=study.get("simulation",False)
    w=Workbook()
    w.remove(w.active)
    rows=evaluate(study)
    for d in rows:inspect_evidence(d,cache)
    if any(a.get("scope")!=b.get("scope") for a,b in zip(rows,study["items"])):
        rows=evaluate({**study,"items":rows})
    if reverse:
        for d in rows:
            if d["decision"]!="已替换":
                d.update(decision="仅查证",rank=None,priority="未排序")
    # Keep unmodified input order for incremental merging, independent of the reading list.
    original={d["id"]:(i,d) for i,d in enumerate(study["items"])}
    visible=rows if reverse else sorted(rows,key=order)
    index=evidence_index(visible)
    detail,focus,first=comparisons(study,index) if not reverse else ([],"",None)
    positions={d["id"]:i for i,d in enumerate(visible,3)}
    links={}
    anchors={}
    for ref,(d,c) in reversed(list(index.items())):
        if c["verified"]:anchors[d["id"]]=ref
    source_rows={ref:i for i,ref in enumerate(index,3)}
    if not reverse:
        overview_rows=[]
        for d in visible:
            key=d["id"]
            source=d.get("source") or {}
            u=source.get("url","")
            link=u if safe_url(u) and not sim else None
            home=(key,jump(SHEETS[1],positions[key]))
            offset=len(detail)+3
            detail.append([home,"阅读定位",d.get("translated_title") or d["title"],d.get("scope"),"","",
                           ("查看引用证据 ↗",jump(SHEETS[3],source_rows[anchors[key]])) if key in anchors else d["audit"]])
            for k,v,origin in [("摘要摘意" if str(d.get("abstract","")).startswith("摘要摘意") else "摘要原文",d.get("abstract"),"来源记录"),("摘要摘意",d.get("abstract_summary"),"摘要概括"),
                               ("中文译文",d.get("translation"),"AI 译文"),("来源质量依据",d.get("quality_basis"),"来源记录")]:
                if v:detail.append([home,k,v,origin,"","",("查看来源 ↗",link) if link else ""])
            for val in d.get("details",[]):
                detail.append([home,*[val.get(k) for k in ("dimension","value","origin","printed","page","location")]])
            page=jump(SHEETS[2],offset)
            links[key]=jump(SHEETS[3],source_rows[anchors[key]]) if key in anchors else page
            reason=d["why"].rstrip("。")+"。"+d.get("reason","")
            overview_rows.append([(key,page),(d.get("translated_title") or d["title"],link),d["decision"],d["priority"],
                        d["score"],d["grade"],d.get("summary"),reason,d.get("scope"),d.get("year"),d.get("language"),
                        d.get("quality","未核实"),d.get("authors"),d.get("venue"),d["status"],d.get("note",""),d.get("adopted",""),
                        d["title"],d.get("doi"),(u,link),d["audit"],source.get("checked"),str(d.get("points") or ""),d.get("access","未知"),
                        d.get("file"),d.get("replaced_by") or d.get("replaces")])
    overview(w,study,rows,reverse,focus,first,links)
    if not reverse:
        labels="文献编号 题名 推荐结果 阅读优先级 综合分 相关性 一句话概括 理由 阅读范围 年份 语言 来源质量 作者 来源 真实性 个人批注 是否采用 原题 DOI 来源链接 核验说明 核验日期 分项分 获取条件 文件名 替换记录".split()
        widths=[14,38,15,16,12,12,41,43,14,10,11,22,22,25,15,26,14,40,23,22,30,16,18,16,22,16]
        s=table(w,SHEETS[1],labels,widths,overview_rows,sim,"C3")
        s.sheet_view.zoomScale=78
        s.print_area=f"A1:K{max(3,len(rows)+2)}"
        s.column_dimensions.group("R","Z",hidden=True)
        dv=DataValidation(type="list",formula1='"是,否,待定"',allow_blank=True)
        s.add_data_validation(dv)
        dv.add(f"Q3:Q{max(3,len(rows)+2)}")
        for i,row in enumerate(visible,3):
            pos,d=original[row["id"]]
            if d.get("comment"):s.cell(i,16).comment=Comment(d["comment"],"ALA")
            if d.get("points"):
                s.cell(i,5).comment=Comment("相关 / 来源 / 证据 / 时效 / 互补（各 0–4）\n"+" / ".join(map(str,d["points"])),"ALA")
                s.cell(i,5).comment.width=245
            data=json.dumps(dict(d,_ala_order=pos),ensure_ascii=False,separators=(",",":"))
            archive(s,i,data)
        conf={k:study[k] for k in ("topic","target","simulation","min_english","from_year","to_year","kinds","summary","pinned","word","comparisons","queries","verdict") if k in study}
        archive(s,1,json.dumps(conf,ensure_ascii=False))
        s.auto_filter.ref=f"A2:{col(s.max_column)}{max(2,len(rows)+2)}"
        table(w,SHEETS[2],"文献编号 分析维度 内容 归属 印刷页 PDF页序 位置或依据".split(),[15,23,72,20,15,15,34],detail,sim)
    selected=refs(rows,subset)
    numbers=numbered([d for d in rows if not d.get('replaced_by')])
    available={d["id"] for d in selected}
    claims=[]
    for ref,(d,c) in index.items():
        key=d["id"]
        eg=example(d,c,available,numbers)
        comment=c["advice"]
        if c["verified"] and c.get("example") and not eg:comment="示范待核对引用序号"
        sec=" · ".join(str(c[k]) for k in ("section","cell") if c.get(k))
        claims.append([key if reverse else (key,jump(SHEETS[1],positions[key])),ref,c.get("statement"),eg,c.get("limits"),
            c["page_display"],c["print_display"],sec,display_quote(c),
            c.get("translation") if c["located"] else "",c.get("relation"),c.get("kind"),c["location"],comment,d["status"]])
    claim_sheet=table(w,SHEETS[3],"文献编号 观点编号 观点或判断 引用示范（AI） 适用限制 PDF页序 印刷页 位置 原文短摘 中文译文 支持关系 类型 原文定位 引用建议 来源状态".split(),
          [14,16,36,49,40,15,16,22,52,40,16,14,16,24,15],claims,sim,"C3")
    claim_sheet.print_area=f"A1:J{max(3,len(claims)+2)}"
    entries=[]
    for d in sorted(selected,key=lambda x:numbers.get(x["id"],float("inf"))):
        key=d["id"]
        u=d["source"]["url"]
        label=formatted(d)
        if label and key in numbers:label=f"[{numbers[key]}] "+label
        entries.append([key if reverse else (key,jump(SHEETS[1],positions[key])),label or "著录信息待补全，暂不复制",
                        d.get("style"),d["title"],(u,u if not sim else None),d["decision"],d.get("adopted","")])
    headers="文献编号 参考文献文本 格式 题名 来源页 推荐结果 是否采用".split()
    if reverse:headers[5]="用途"
    table(w,SHEETS[4],headers,[14,88,20,40,32,15,14],entries,sim)
    if Path(path).exists():raise ValueError("请使用新文件名")
    with Path(path).open("xb") as f:w.save(f)
    checked=load_workbook(path)
    if checked.sheetnames!=w.sheetnames or any(c.data_type=="f" for sh in checked for row in sh for c in row):
        raise ValueError("回读发现结构或公式异常")
    if not reverse and rows and [x[0] for x in list(checked[SHEETS[1]].values)[2:]]!=[d["id"] for d in visible]:
        raise ValueError("文献编号不一致")
    if claims and len(claims)!=checked[SHEETS[3]].max_row-2:raise ValueError("观点数量不一致")
    checked.close()
    return rows

def restore(path):
    with zipfile.ZipFile(path) as z:
        if sum(n.file_size for n in z.infolist())>100*1024**2:raise ValueError("旧工作簿解压后过大")
    w=load_workbook(path,keep_links=False)
    if SHEETS[1] in w.sheetnames:
        s=w[SHEETS[1]]
        project=json.loads("".join(str(x.value or "") for x in s[1][26:]))
        items=[]
        for row in s.iter_rows(min_row=3):
            if not row[0].value or row[0].value=="当前没有符合条件的条目。":continue
            d=json.loads("".join(str(x.value or "") for x in row[26:]))
            if d["id"]!=row[0].value:raise ValueError("工作表的编号与存档不符，请检查排序范围")
            d.update(note=row[15].value or "",adopted=row[16].value or "",comment=row[15].comment.text if row[15].comment else "")
            items.append(d)
        items.sort(key=lambda x:x.get("_ala_order",0))
        for d in items:d.pop("_ala_order",None)
        return dict(**project,items=items)
    if "文献总览" not in w.sheetnames: raise ValueError("请提供完整研究工作簿")
    # Preserve legacy fields. Never promote legacy 'verified' labels automatically.
    data={}
    for sh in sorted(w,key=lambda x:x.title!="文献总览"):
        if sh.max_row>30000 or sh.max_column>300:raise ValueError("旧表范围过大")
        headers=None
        for row in sh:
            vals=[str(c.value) if c.value is not None else "" for c in row]
            if headers is None:
                if "文献编号" in vals:headers=vals
                continue
            r=dict(zip(headers,vals))
            key=r.get("文献编号")
            if not key:continue
            if sh.title=="文献总览":
                if key in data:raise ValueError("旧编号重复")
                d=dict(id=key,title=r.get("题名") or r.get("题名（按原文）") or r.get("文献标题") or r.get("标题") or "",
                       authors=r.get("作者"),year=r.get("年份"),venue=r.get("来源"),doi=r.get("DOI"),
                       note=r.get("个人批注") or r.get("人工批注") or r.get("批注") or "",details=[],scope="题录")
                if not d["title"]:raise ValueError("旧表缺题名，请核对列名")
                data[key]=d
            if key in data:
                comments=[cell.comment.text for cell in row if cell.comment]
                d=data[key]
                if comments:d["comment"]="\n".join([d.get("comment",""),*comments]).strip()
                d["details"].append(dict(dimension="旧表 · "+sh.title,origin="历史记录，待重核",
                                         value=" | ".join(f"{k}={v}" for k,v in r.items() if v)))
    if not data:raise ValueError("未找到旧表编号")
    simulated=any("模拟" in str(sh["A1"].value or "") for sh in w)
    return dict(topic="",simulation=simulated,items=list(data.values()))
