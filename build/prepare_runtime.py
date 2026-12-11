"""Copy a clean, relocatable CPython 3.11 x64 installation (not a venv)."""
import shutil, sys, struct
from pathlib import Path

def main():
    if sys.platform!='win32' or sys.version_info[:2]!=(3,11) or struct.calcsize('P')!=8:
        raise SystemExit('Requires Windows x64 + Python 3.11 x64')
    base=Path(sys.base_prefix); dest=Path(sys.argv[1]).resolve()
    dest.mkdir(parents=True,exist_ok=False)
    for path in base.iterdir():
        if path.is_file() and (path.suffix.lower() in ('.exe','.dll','.pyd') or path.name.lower() in ('license.txt','news.txt')):
            shutil.copy2(path,dest/path.name)
    for name in ('DLLs','Lib','tcl','include','libs'):
        src=base/name
        if src.is_dir(): shutil.copytree(src,dest/name,ignore=shutil.ignore_patterns('__pycache__','site-packages','test','tests','idlelib','tkinter.test'))
    (dest/'Lib'/'site-packages').mkdir(exist_ok=True)
    for path in ('python.exe','pythonw.exe','Lib/ensurepip','tcl'):
        if not (dest/path).exists(): raise SystemExit(f'Incomplete Python runtime: {path}')

if __name__=='__main__': main()
