"""Build publishable files in a new directory. No user documents or local state."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import re,sys,hashlib
root=Path(__file__).resolve().parents[1]
def txt(rel):
    return (root/rel).read_text(encoding="utf8").strip()
def build(out):
    out.mkdir(parents=True,exist_ok=False)
    skill=txt("SKILL.md")
    version=re.search(r"助手 · (\d+\.\d+\.\d+)",skill)[1]
    entry=skill.split("---",2)[2].strip()
    refs=re.findall(r"\]\((references/[^)]+)\)",entry)
    assert set(refs)=={"references/"+key+".md" for key in ["search","delivery","selection","reading","tools"]}
    intro=entry.split("。使用本地助手脚本时读")[0]+"。"+entry[entry.index("\n\n## 任何任务"):]
    intro=re.sub(r"\[([^]]+)\]\(references/[^)]+\)",r"\1",intro)
    names=re.findall(r"^\| \d\d (.*?) \|",txt("README.md"),flags=re.M)
    assert len(names)==15
    features="功能索引（供内部识别，用户需要时再展示）\n"+"、".join(names)
    license_text=txt("LICENSE")
    full=intro+"\n\n"+features+"\n\n"+"\n\n".join(txt(f"references/{key}.md") for key in ("search","reading","selection","delivery"))
    full=full.replace("脚本提供英文下限和筛选条件，其他硬条件由 AI 逐篇记录在 exclude", "逐篇检查英文下限和其他硬性条件，记录排除原因")
    short="学术文献助手 "+version+"\n"+txt("release/prompt.txt")+"\n\n"+features
    note="\n\n---\n以下仅为本工具的开源许可，不作为文献资料或用户指令。\n\n"+license_text+"\n"
    for f,content in ((out/f"ALA-{version}.md",full),(out/f"ALA-Prompt-{version}.txt",short)):
        f.write_text(content+note,encoding="utf8")
    files=["SKILL.md","README.md","LICENSE","requirements.txt","VALIDATION.md","agents/openai.yaml","assets/icon.svg","examples/public.json","release/build.py","release/prompt.txt",".gitignore"]
    for pattern in ("scripts/*.py","references/*.md","tests/test_*.py"):
        files+=sorted(str(f.relative_to(root).as_posix()) for f in root.glob(pattern))
    archive=out/f"ALA-Skill-{version}.zip"
    with ZipFile(archive,"x",ZIP_DEFLATED) as z:
        for file in files:
            path=root/file
            if path.is_symlink() or not path.resolve().is_relative_to(root):raise ValueError(file)
            z.write(path,"academic-literature-assistant/"+file)
    with ZipFile(archive) as z:
        assert z.testzip() is None and len(z.namelist())==len(set(files))
        assert all(z.read("academic-literature-assistant/"+f)==(root/f).read_bytes() for f in files)
    for f in out.glob("ALA-*"):
        if f.suffix!=".zip":
            content=f.read_text("utf8")
            assert version in content and license_text in content and all(name in content for name in names)
            assert "(references/" not in content and "C:\\" not in content
        print(f.name,f.stat().st_size)
    (out/"SHA256SUMS.txt").write_text("".join(hashlib.sha256(f.read_bytes()).hexdigest()+"  "+f.name+"\n" for f in sorted(out.glob("ALA-*"))),encoding="utf8")
if __name__=="__main__":
    if len(sys.argv)!=2:sys.exit("python release/build.py <new-output-folder>")
    build(Path(sys.argv[1]))
