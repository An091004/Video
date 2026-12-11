"""Small Windows EXE launcher. Heavy AI runtime is shipped beside it."""
import os, subprocess, sys
from pathlib import Path
from tkinter import Tk, messagebox

def main():
    root = Path(sys.executable).resolve().parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parent
    python = root/'runtime'/'pythonw.exe'
    script = root/'app'/'app.py'
    try:
        if not python.is_file() or not script.is_file(): raise FileNotFoundError('Thiếu runtime hoặc app. Hãy chạy lại bộ cài DoRa Studio.')
        env=dict(os.environ)
        for key in ('PYTHONHOME','PYTHONPATH','VIRTUAL_ENV'): env.pop(key,None)
        env['PYTHONNOUSERSITE']='1'
        data=Path(env.get('LOCALAPPDATA',str(Path.home())))/'DoRaStudio'; data.mkdir(parents=True,exist_ok=True)
        # PyInstaller changes Windows DLL lookup for itself; restore the OS default for child processes.
        if sys.platform=='win32':
            import ctypes
            ctypes.windll.kernel32.SetDllDirectoryW(None)
        with (data/'startup.log').open('ab') as log:
            subprocess.Popen([str(python),str(script)],cwd=str(root/'app'),env=env,stdout=log,stderr=log,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    except Exception as exc:
        ui=Tk(); ui.withdraw(); messagebox.showerror('DoRa Studio',str(exc)); ui.destroy()

if __name__=='__main__': main()
