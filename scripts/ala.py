"""Local helper for Academic Literature Assistant. This command makes no HTTP requests."""
from pathlib import Path
import sys, json, argparse
sys.path.insert(0,str(Path(__file__).resolve().parent))
from engine import merge,evaluate
from book import write,restore
from pages import batch
from exports import export

def read(path):
    f=Path(path)
    return restore(f) if f.suffix.lower()==".xlsx" else json.loads(f.read_text("utf-8-sig"))

def save(data,dest):
    with Path(dest).open("x",encoding="utf8") as f:
        json.dump(data,f,ensure_ascii=False,indent=2)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    subs=p.add_subparsers(dest='action',required=True)
    a=subs.add_parser("extract")
    a.add_argument("folder")
    a.add_argument("cache")
    a.add_argument("--limit",type=int)
    for task in ["render","restore","merge"]:
        a=subs.add_parser(task)
        a.add_argument("input")
        if task=="merge":a.add_argument("patch")
        a.add_argument("output")
        if task=="render":
            a.add_argument("--cache")
            a.add_argument("--reverse",action="store_true")
            a.add_argument("--subset",choices=["all","recommended","adopted"],default="all")
    args=p.parse_args()
    if args.action=="extract":
        result=batch(args.folder,args.cache,args.limit)
        print(json.dumps({k:sum(e["status"]==k for e in result) for k in sorted({e["status"] for e in result})},ensure_ascii=False))
        return
    data=read(args.input)
    if args.action=="merge":data=merge(data,read(args.patch))
    if args.action!="render":
        save(data,args.output)
    elif Path(args.output).suffix.lower()==".xlsx":
        if args.reverse and args.subset=="recommended":
            raise ValueError("论点查证不选文，请用 all 或 adopted")
        rows=write(data,args.output,args.cache,args.reverse,args.subset)
        if args.reverse:
            claims=[c for d in rows if not d.get("replaced_by") for c in d.get("claims",[])]
            print(f"查证观点 {len(claims)} 条，引用候选 {sum(c['verified'] for c in claims)} 条")
        else:
            print(f"共 {len(rows)} 条记录，推荐 {sum(d['decision']=='推荐' for d in rows)} 篇")
    else:
        if data.get("simulation"): raise ValueError("模拟项目不产生可导入正式文献库的文件")
        export(args.output,evaluate(data),args.subset,data.get("word",{}))

if __name__=='__main__':
    try:main()
    except (OSError,ValueError,KeyError,TypeError,AttributeError,IndexError) as e: sys.exit(f"未完成，请检查输入。{e}")
