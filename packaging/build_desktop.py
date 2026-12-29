"""Build and smoke-test the native UBAAS CPU preview on the current operating system."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import importlib.metadata as md
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.desktop_release.version import VERSION

def run(args,**kw):
    subprocess.run([str(x) for x in args],check=True,cwd=ROOT,**kw)

def facts():
    os_name={"Windows":"windows","Linux":"linux","Darwin":"macos"}[platform.system()]
    arch={"AMD64":"x86_64","x86_64":"x86_64","arm64":"arm64","aarch64":"arm64"}[platform.machine()]
    if (os_name,arch) not in {("windows","x86_64"),("linux","x86_64"),("macos","arm64")}:
        raise ValueError("This preview supports Windows/Linux x64 and macOS Apple Silicon.")
    return os_name,arch

def notices(output):
    output.mkdir()
    packages=[]
    for dist in sorted(md.distributions(),key=lambda d:d.metadata["Name"].lower()):
        name=dist.metadata["Name"]; version=dist.version
        packages.append({"name":name,"version":version,"license":dist.metadata.get("License-Expression") or dist.metadata.get("License") or "See package metadata/license"})
        folder=output/(name.replace("/","_").replace("\\","_")+"-"+version)
        for file in dist.files or []:
            if not any(x in file.name.lower() for x in ("license","licence","copying","notice")):continue
            if not any(x.endswith(".dist-info") for x in file.parts):continue
            src=dist.locate_file(file)
            if src.is_file():
                dest=folder.joinpath(*file.parts[1:]);dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(src,dest)
    (output/"dependencies.json").write_text(json.dumps(packages,indent=2),encoding="utf-8")
    (output/"README.txt").write_text("Build-environment dependency metadata and notices. This is not a legal compliance determination. Review all redistributed Qt, OpenCV, PyTorch and other licenses, including source/relinking obligations, before public distribution. No UBAAS project license is granted by this report.\n",encoding="utf-8")
    for p in (ROOT/"src").rglob("*LICENSE*"):
        if p.is_file():
            dest=output/"project-vendored"/p.relative_to(ROOT);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest)

def build(a):
    os_name,arch=facts()
    out=a.output.resolve()
    # Do not silently overwrite previous bundles.
    if out.exists() and any(out.iterdir()):raise ValueError("Choose a new empty --output directory.")
    out.mkdir(parents=True,exist_ok=True)
    artifact=out/"artifacts";artifact.mkdir()
    name=f"UBAAS-{VERSION}-{os_name}-{arch}"
    try:commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True,stderr=subprocess.DEVNULL).strip()
    except (OSError,subprocess.CalledProcessError):commit="source archive candidate"
    if a.commit and commit!=a.commit:raise ValueError("Source commit differs from requested commit")
    if a.tag and a.tag!="v"+VERSION:raise ValueError("Tag does not match package version")
    import torch
    if torch.version.cuda is not None:raise ValueError("CPU-only release required")
    info={"version":VERSION,"profile":"cpu","source":commit,"platform":platform.platform(),"arch":arch,"python":sys.version.split()[0],"torch":torch.__version__,"built_utc":datetime.now(timezone.utc).isoformat()}
    data=out/"build-info.json";data.write_text(json.dumps(info,indent=2),encoding="utf-8")
    notice=out/"THIRD_PARTY_NOTICES";notices(notice)
    torch.manual_seed(0)
    model=torch.nn.Sequential(torch.nn.AdaptiveAvgPool2d((1,1)),torch.nn.Flatten(),torch.nn.Linear(3,512)).eval()
    fixture=out/"smoke-model.pt2"
    torch.export.save(torch.export.export(model,(torch.zeros(1,3,256,128),)),fixture)
    args=[sys.executable,"-m","PyInstaller","--noconfirm","--clean","--onedir","--windowed","--name","UBAAS","--paths",ROOT,"--collect-submodules","src.gui.features","--collect-data","tzdata","--hidden-import","tzdata","--hidden-import","logging.config"]
    for module in ("sqlalchemy.dialects.postgresql.psycopg","psycopg_binary","psycopg.pq","alembic.ddl.postgresql","alembic.runtime.environment","alembic.runtime.migration","alembic.autogenerate"):
        args+=["--hidden-import",module]
    for path,dest in [(ROOT/"alembic","alembic"),(ROOT/"alembic.ini","."),(data,"."),(fixture,"."),(notice,"THIRD_PARTY_NOTICES"),(ROOT/"docs/DESKTOP_RELEASE.md",".")]:
        args+=["--add-data",f"{path}:{dest}"]
    for excluded in ("ultralytics","mlflow","torchvision","pytest","pgserver","tkinter"):
        args+=["--exclude-module",excluded]
    if os_name=="macos":args+=["--osx-bundle-identifier","org.ubaas.research","--target-architecture","arm64"]
    args+=["--workpath",out/"work","--distpath",out/"dist","--specpath",out,ROOT/"packaging/desktop_entry.py"]
    run(args)
    dist=out/"dist"/("UBAAS.app" if os_name=="macos" else "UBAAS")
    exe=dist/("Contents/MacOS/UBAAS" if os_name=="macos" else "UBAAS.exe" if os_name=="windows" else "UBAAS")
    env=dict(os.environ,QT_QPA_PLATFORM="offscreen")
    report=artifact/(name+"-smoke.json")
    run([exe,"--smoke-report",report],env=env,timeout=240)
    if json.loads(report.read_text())["status"]!="passed":raise RuntimeError("Frozen smoke failed")
    if a.database_smoke:
        report=artifact/(name+"-database-smoke.json")
        run([exe,"--database-smoke","--smoke-report",report],env=env,timeout=300)
        if json.loads(report.read_text())["status"]!="passed":raise RuntimeError("Database smoke failed")
    if os_name=="windows":
        shutil.make_archive(str(artifact/name),"zip",dist.parent,dist.name)
        if not a.iscc:raise ValueError("Pass --iscc to the Inno Setup compiler")
        run([a.iscc,f"/DAppVersion={VERSION}",f"/DSourceDir={dist}",f"/DOutputDir={artifact}",f"/DOutputName={name}-setup",ROOT/"packaging/windows.iss"])
    elif os_name=="linux":
        with tarfile.open(artifact/(name+".tar.gz"),"w:gz",compresslevel=5) as tf:tf.add(dist,arcname="UBAAS")
        deb=out/"deb";target=deb/"opt/ubaas";shutil.copytree(dist,target,symlinks=True)
        m=deb/"DEBIAN";m.mkdir()
        (m/"control").write_text(f"Package: ubaas\nVersion: {VERSION}\nArchitecture: amd64\nMaintainer: UBAAS project\nDepends: libc6 (>= {platform.libc_ver()[1]}), libgl1, libegl1, libxkbcommon0, libxkbcommon-x11-0, libxcb-cursor0, libxcb-xinerama0, libxcb-icccm4, libxcb-image0, libxcb-keysyms1, libxcb-render-util0, libxcb-shape0, libxcb-randr0, libxcb-xfixes0, libfontconfig1, libnss3, libglib2.0-0t64 | libglib2.0-0\nDescription: UBAAS research workspace (preview); PostgreSQL required\n",encoding="utf-8")
        desktop=deb/"usr/share/applications/ubaas.desktop";desktop.parent.mkdir(parents=True)
        desktop.write_text("[Desktop Entry]\nName=UBAAS\nExec=/opt/ubaas/UBAAS\nType=Application\nCategories=Science;Education;\nTerminal=false\n",encoding="utf-8")
        run(["dpkg-deb","--root-owner-group","-Zzstd","-z9","--build",deb,artifact/(name+".deb")])
    else:
        dmg=out/"dmg";dmg.mkdir()
        run(["ditto",dist,dmg/"UBAAS.app"])
        (dmg/"Applications").symlink_to("/Applications")
        run(["hdiutil","create","-volname","UBAAS","-srcfolder",dmg,"-ov","-format","UDZO",artifact/(name+".dmg")])
    shutil.copyfile(data,artifact/(name+"-build-info.json"))
    shutil.copyfile(ROOT/"docs/DESKTOP_RELEASE.md",artifact/(name+"-installation.md"))
    finalize(artifact,name)
    print("Native artifacts:",artifact)

def finalize(artifact,name):
    with (artifact/(name+"-SHA256SUMS.txt")).open("w",encoding="utf-8") as f:
        for path in sorted(artifact.iterdir()):
            if path.name.endswith("-SHA256SUMS.txt") or not path.is_file():continue
            with path.open("rb") as stream:digest=__import__("hashlib").file_digest(stream,"sha256").hexdigest()
            f.write(f"{digest}  {path.name}\n")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True);p.add_argument("--iscc",type=Path)
    p.add_argument("--database-smoke",action="store_true");p.add_argument("--commit");p.add_argument("--tag")
    build(p.parse_args())
