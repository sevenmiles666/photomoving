"""Local prototype HTTP glue. Native C++ performs depth post-processing."""
from __future__ import annotations
import argparse
import base64
import binascii
import hmac
import io
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import BoundedSemaphore, Lock
from urllib.parse import urlsplit

from PIL import Image, ImageOps, UnidentifiedImageError

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
SAMPLE = ROOT / "assets" / "lake-demo.jpg"
MAX_UPLOAD = 15 * 1024 * 1024
MAX_BODY = (MAX_UPLOAD * 4 + 2) // 3 + 4096
Image.MAX_IMAGE_PIXELS = 20_000_000
CAPTION_LIMIT = 120
LOC_LIMIT = 30
CARD_ID = r"[0-9a-f]{32}"
MAP = {"/": ("create.html", "text/html; charset=utf-8"),
       "/style.css": ("style.css", "text/css; charset=utf-8"),
       "/create.js": ("create.js", "text/javascript; charset=utf-8"),
       "/view.js": ("view.js", "text/javascript; charset=utf-8"),
       "/parallax.js": ("parallax.js", "text/javascript; charset=utf-8"),
       "/postcard.js": ("postcard.js", "text/javascript; charset=utf-8"),
       "/scene.js": ("scene.js", "text/javascript; charset=utf-8")}
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' blob:; "
       "object-src 'none'; connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")

class Problem(Exception):
    def __init__(self, status: int, message: str):
        self.status, self.message = status, message

def decode_photo(raw: bytes) -> Image.Image:
    try:
        with Image.open(io.BytesIO(raw)) as img:
            if img.format not in {"JPEG", "PNG", "WEBP"} or getattr(img, "n_frames", 1) != 1:
                raise Problem(400, "请选择单张 JPEG、PNG 或 WebP。")
            if img.width * img.height > Image.MAX_IMAGE_PIXELS:
                raise Problem(400, "照片超过 2000 万像素，请先在本地缩小。")
            base = ImageOps.exif_transpose(img).convert("RGB")
            base.info.clear()
            base.thumbnail((1920, 1920), Image.Resampling.LANCZOS)
            if min(base.size) < 32:
                raise Problem(400, "照片太窄，每边至少需要 32 像素。")
            return base
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError) as exc:
        raise Problem(400, "图片无法读取，或像素数量过大。") from exc

class CardStore:
    def __init__(self, directory: Path, engine: Path, model_path: Path | None):
        self.directory, self.engine = directory, engine
        self.directory.mkdir(parents=True, exist_ok=True)
        from desktop_bridge import DesktopBridge
        self.desktop = DesktopBridge(ROOT, self.directory)
        self.model = None
        self.model_lock = Lock()
        self.work = BoundedSemaphore(2)
        if model_path:
            if not model_path.is_file():
                raise SystemExit("没有找到指定的 ONNX 模型。")
            from model import DepthModel
            self.model = DepthModel(model_path.resolve())

    def generate(self, data: dict) -> dict:
        caption, loc = data.get("caption", ""), data.get("location", "")
        if not isinstance(caption, str) or len(caption.strip()) > CAPTION_LIMIT:
            raise Problem(400, "请写一段 最多 120 字的留言。")
        if not isinstance(loc, str) or len(loc.strip()) > LOC_LIMIT:
            raise Problem(400, "地点最多 30 字。")
        try:
            caption.encode("utf-8")
            loc.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise Problem(400, "留言或地点含无效字符。") from exc
        if data.get("sample") is True:
            raw = SAMPLE.read_bytes()
        else:
            s = data.get("photo", "")
            if not isinstance(s, str) or not s or len(s) > MAX_BODY:
                raise Problem(400, "请选择不超过 15 MB 的照片。")
            try:
                raw = base64.b64decode(s, validate=True)
            except (binascii.Error, ValueError) as exc:
                raise Problem(400, "照片数据格式不正确。") from exc
        if not raw or len(raw) > MAX_UPLOAD:
            raise Problem(400, "请选择不超过 15 MB 的照片。")
        if not self.work.acquire(blocking=False):
            raise Problem(503, "正在生成其他明信片，请稍后重试。")
        try:
            img = decode_photo(raw)
            key, token = secrets.token_hex(16), secrets.token_hex(32)
            folder = Path(tempfile.mkdtemp(prefix=".working-",dir=self.directory))
            try:
                # save() does not copy EXIF or other metadata unless explicitly passed.
                img.save(folder/"photo.jpg","JPEG",quality=94,optimize=True)
                work_img = img.copy()
                work_img.thumbnail((640,640), Image.Resampling.LANCZOS)
                w,h = work_img.size
                (folder/"rgb.tmp").write_bytes(work_img.tobytes())
                if self.model:
                    with self.model_lock:
                        distance=self.model(work_img)
                    (folder/"depth-in.tmp").write_bytes(distance.tobytes())
                    source=str(folder/"depth-in.tmp")
                else:
                    source="--demo"
                result=subprocess.run([str(self.engine),str(w),str(h),str(folder/"rgb.tmp"),
                                       source,str(folder/"depth-out.tmp")],check=True,
                                      capture_output=True,text=True,timeout=45)
                meta=json.loads(result.stdout)
                refined=Image.frombytes("L",(w,h),(folder/"depth-out.tmp").read_bytes())
                refined.save(folder/"depth.png",optimize=True)
                from layers import make_layers
                layer_meta = make_layers(img, refined, folder)
                for temporary in folder.glob("*.tmp"):
                    temporary.unlink()
                private={"id":key,"caption":caption.strip(),"location":loc.strip(),
                         "width":img.width,"height":img.height, "amplitude":meta["amplitude"],
                         "mode":meta["mode"],"delete_token":token, **layer_meta}
                (folder/"card.json").write_text(json.dumps(private,ensure_ascii=False),encoding="utf-8")
                folder.rename(self.directory/key)
                return {"path":"/p/"+key,"delete_token":token,"mode":meta["mode"]}
            finally:
                if folder.exists():
                    shutil.rmtree(folder)
        finally:
            self.work.release()

    def card(self,key):
        folder=self.directory/key
        try:
            return folder,json.loads((folder/"card.json").read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise Problem(404,"明信片不存在或已撤回。") from exc

    def revoke(self,key,token):
        folder, card = self.card(key)
        if not isinstance(token,str) or not token.isascii() or not hmac.compare_digest(token, card["delete_token"]):
            raise Problem(403,"撤回凭据不正确。")
        hidden=self.directory/(".revoked-"+key)
        try:
            folder.rename(hidden)
        except FileNotFoundError as exc:
            raise Problem(404,"明信片不存在或已撤回。") from exc
        shutil.rmtree(hidden)

class Http(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self, addr, store):
        self.store=store
        self.slots=BoundedSemaphore(12)
        super().__init__(addr,Handler)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request,client_address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request,client_address)
        finally:
            self.slots.release()

class Handler(BaseHTTPRequestHandler):
    server_version="TripWindow"
    sys_version=""
    def setup(self):
        self.request.settimeout(18)
        super().setup()

    def send(self,status,content_type,data):
        self.send_response(status)
        self.send_header("Content-Type",content_type)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Security-Policy",CSP)
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("X-Robots-Tag","noindex, nofollow")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def send_json(self,status,data):
        self.send(status,"application/json; charset=utf-8",json.dumps(data,ensure_ascii=False).encode("utf-8"))

    def validate_host(self):
        port=self.server.server_port
        allowed={f"127.0.0.1:{port}", f"localhost:{port}"}
        if port==80:
            allowed.update(("127.0.0.1","localhost"))
        if self.headers.get("Host","") not in allowed:
            raise Problem(403,"仅接受本机地址。")

    def read_json(self):
        if self.headers.get_content_type() != "application/json":
            raise Problem(415,"请求必须使用 JSON。")
        origin=self.headers.get("Origin")
        host=self.headers.get("Host")
        if origin and origin not in {"http://"+str(host),"https://"+str(host)}:
            raise Problem(403,"不允许跨站提交。")
        if self.headers.get("Transfer-Encoding"):
            raise Problem(400,"不支持流式上传。")
        n=self.headers.get("Content-Length","")
        if not re.fullmatch(r"[0-9]{1,8}",n) or not 0 < int(n) <= MAX_BODY:
            raise Problem(413,"上传体积超限或为空。")
        try:
            data=json.loads(self.rfile.read(int(n)).decode("utf-8"))
            if not isinstance(data,dict):
                raise ValueError("expected object")
            return data
        except (UnicodeDecodeError,ValueError,RecursionError) as exc:
            raise Problem(400,"请求内容不是有效的 JSON。") from exc

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        try:
            self.validate_host()
            path=urlsplit(self.path).path
            if path == "/api/desktop/status":
                self.send_json(200, self.server.store.desktop.status())
                return
            if path == "/api/scenes":
                cards = []
                for entry in self.server.store.directory.iterdir():
                    if re.fullmatch(CARD_ID, entry.name):
                        try:
                            _, item = self.server.store.card(entry.name)
                            cards.append({k:v for k,v in item.items() if k != "delete_token"})
                        except (Problem, OSError, ValueError):
                            continue
                self.send_json(200, {"scenes": cards[-100:][::-1]})
                return
            if path in MAP:
                file,typ=MAP[path]
                self.send(200,typ,(WEB/file).read_bytes())
                return
            if path=="/sample.jpg":
                self.send(200,"image/jpeg",SAMPLE.read_bytes())
                return
            match=re.fullmatch(r"/(?:p|wallpaper)/("+CARD_ID+")",path)
            if match:
                self.server.store.card(match[1])
                self.send(200,"text/html; charset=utf-8",(WEB/"view.html").read_bytes())
                return
            match=re.fullmatch(r"/api/cards/("+CARD_ID+r")(?:/(photo\.jpg|depth\.png|layer-[0-3]\.png))?",path)
            if not match:
                raise Problem(404,"没有这个页面。")
            folder, card=self.server.store.card(match[1])
            if match[2]:
                f=match[2];typ="image/jpeg" if f=="photo.jpg" else "image/png"
                self.send(200,typ,(folder/f).read_bytes())
            else:
                self.send_json(200,{k:v for k,v in card.items() if k!="delete_token"})
        except Problem as exc:
            self.send_json(exc.status,{"error":exc.message})
        except FileNotFoundError:
            self.send_json(404,{"error":"素材不存在或已撤回。"})

    def do_POST(self):
        try:
            self.validate_host()
            path=urlsplit(self.path).path
            match = re.fullmatch(r"/api/cards/("+CARD_ID+r")/settings", path)
            if match:
                data = self.read_json()
                strength = data.get("strength")
                soft = data.get("soft", False)
                if isinstance(strength, bool) or not isinstance(strength, (int, float)) or strength not in (.2, .4, .65):
                    raise Problem(400, "请选择微动、自然或增强档位。")
                if not isinstance(soft, bool):
                    raise Problem(400, "柔焦设置应为布尔值。")
                settings = {"strength": strength, "soft": soft}
                with self.server.store.model_lock:
                    folder, card = self.server.store.card(match[1])
                    card["settings"] = settings
                    temporary = folder / "card.json.tmp"
                    temporary.write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")
                    os.replace(temporary, folder / "card.json")
                self.send_json(200, {"saved": True, "settings": settings})
                return
            match = re.fullmatch(r"/api/cards/("+CARD_ID+r")/note", path)
            if match:
                data = self.read_json()
                caption, location = data.get("caption", ""), data.get("location", "")
                if not isinstance(caption, str) or len(caption) > 120 or not isinstance(location, str) or len(location) > 30:
                    raise Problem(400, "留言最多 120 字，地点最多 30 字。")
                with self.server.store.model_lock:
                    folder, card = self.server.store.card(match[1])
                    card.update(caption=caption, location=location)
                    temporary = folder / "card.json.tmp"
                    temporary.write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")
                    os.replace(temporary, folder / "card.json")
                self.send_json(200, {"saved":True})
                return
            if path == "/api/desktop":
                data = self.read_json()
                key = data.get("id", "")
                if not isinstance(key, str) or not re.fullmatch(CARD_ID, key):
                    raise Problem(400, "请先选择已保存的作品。")
                _, card = self.server.store.card(key)
                settings = card.get("settings", {})
                strength = data.get("strength", settings.get("strength", .4))
                if isinstance(strength, bool) or not isinstance(strength, (int, float)) or not .2 <= strength <= 1.3:
                    raise Problem(400, "强度应在 0.2 到 1.3 之间。")
                soft = 1 if data.get("soft", settings.get("soft", False)) is True else 0
                self.send_json(200, self.server.store.desktop.start(f"http://127.0.0.1:{self.server.server_port}/wallpaper/{key}?strength={strength}&soft={soft}"))
                return
            if path == "/api/desktop/stop":
                self.read_json()
                self.send_json(200, self.server.store.desktop.stop())
                return
            if path=="/api/cards":
                self.send_json(201,self.server.store.generate(self.read_json()))
                return
            match=re.fullmatch(r"/api/cards/("+CARD_ID+r")/revoke",path)
            if not match:
                raise Problem(404,"没有这个页面。")
            self.server.store.revoke(match[1],self.read_json().get("token"))
            self.send_json(200,{"revoked":True})
        except Problem as exc:
            self.send_json(exc.status,{"error":exc.message})
        except (BrokenPipeError,ConnectionResetError):
            return
        except TimeoutError:
            self.send_json(408,{"error":"上传超时，请重试。"})
        except Exception as exc:
            self.log_error("generation error: %s",type(exc).__name__)
            self.send_json(500,{"error":"生成没有完成，请尝试另一张照片；若问题持续，请查看本地服务日志。"})

def main():
    parser=argparse.ArgumentParser(description="旅窗本地审阅原型")
    parser.add_argument("--port",type=int,default=8765)
    parser.add_argument("--data",type=Path,default=ROOT/"data")
    parser.add_argument("--model",type=Path,help="optional path to the pinned local .onnx file")
    args=parser.parse_args()
    engine=ROOT/"build"/("depth.exe" if os.name=="nt" else "depth")
    if not engine.is_file():
        raise SystemExit("请先运行 python build.py 编译 C++ 内核。")
    store=CardStore(args.data.resolve(),engine,args.model)
    with Http(("127.0.0.1",args.port),store) as http:
        print(f"旅窗: http://127.0.0.1:{http.server_port} | {('模型模式' if store.model else '演示深度模式')}",flush=True)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass

if __name__=="__main__":
    main()
