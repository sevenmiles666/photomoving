"""Build the portable C++17 processor on Linux/macOS or Windows."""
from pathlib import Path
import os
import shutil
import subprocess

root=Path(__file__).resolve().parent
compiler=os.environ.get("CXX") or next((x for x in ("g++","clang++","cl") if shutil.which(x)), None)
if not compiler:
    raise SystemExit("No C++17 compiler. On Windows use MinGW g++ or the Visual Studio Developer Command Prompt.")
build=root/"build"
build.mkdir(exist_ok=True)
output=build/("depth.exe" if os.name=="nt" else "depth")
source=root/"src"/"depth.cpp"
if Path(compiler).stem.lower()=="cl":
    args=[compiler,"/nologo","/std:c++17","/EHsc","/W4","/O2",str(source),"/Fe:"+str(output)]
else:
    args=[compiler]+(["-municode"] if os.name=="nt" else [])+["-std=c++17","-O2","-Wall","-Wextra","-Wpedantic","-Werror",str(source),"-o",str(output)]
subprocess.run(args,check=True,cwd=build)
print(output)
