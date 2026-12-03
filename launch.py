"""Run the bundled Windows prototype or a locally built development copy."""
import argparse
import os
from pathlib import Path
import threading
import webbrowser

from server import ROOT, CardStore, Http

def main():
    ap=argparse.ArgumentParser(description="景窗 · 本地交互壁纸")
    ap.add_argument("--no-browser",action="store_true")
    ap.add_argument("--port",type=int,default=8765)
    ap.add_argument("--data",type=Path)
    ap.add_argument("--demo",action="store_true",help="skip neural inference and use illustrative depth")
    args=ap.parse_args()
    binary=ROOT/"build"/("depth.exe" if os.name=="nt" else "depth")
    if not binary.is_file():
        ap.exit(2,"Missing native executable. Run python build.py, or use the Windows package.\n")
    checkpoint=ROOT/"model"/"depth-small.onnx"
    model=checkpoint if checkpoint.is_file() and not args.demo else None
    store=CardStore((args.data or ROOT/"data").resolve(),binary,model)
    try:
        http=Http(("127.0.0.1",args.port),store)
    except OSError:
        if args.port!=8765:
            raise
        http=Http(("127.0.0.1",0),store)
    with http:
        url=f"http://127.0.0.1:{http.server_port}/"
        print(f"Jing Window: {url}",flush=True)
        print(("Depth Anything V2 Small" if model else "Illustrative depth (demo only)") + ". Keep this window open. Ctrl+C to stop.",flush=True)
        if not args.no_browser:
            def open_browser():
                try:webbrowser.open_new_tab(url)
                except Exception:pass
            threading.Thread(target=open_browser,daemon=True).start()
        try:http.serve_forever()
        except KeyboardInterrupt:pass
        finally:store.desktop.stop()

if __name__=="__main__":main()
