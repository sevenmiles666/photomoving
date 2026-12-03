"""Repeatable engine + HTTP integration tests. Run from the project root."""
import base64
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from server import CardStore, Http

ENGINE=ROOT/"build"/("depth.exe" if os.name=="nt" else "depth")
OVERRIDE=os.environ.get("TRIP_TEST_MODEL")
MODEL=Path(OVERRIDE) if OVERRIDE else ROOT/"model"/"depth-small.onnx"

class NativeTests(unittest.TestCase):
    def test_exact_input_validation(self):
        with tempfile.TemporaryDirectory() as temp:
            rgb=Path(temp)/"rgb"
            rgb.write_bytes(b"short")
            out=subprocess.run([str(ENGINE),"12","12",str(rgb),"--demo",str(Path(temp)/"out")],capture_output=True)
            self.assertNotEqual(out.returncode,0)
            self.assertIn(b"incorrect input byte count",out.stderr)

    def test_flat_depth_suppresses_motion(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            rgb,z,out=[root/x for x in ("rgb","z","out")]
            rgb.write_bytes(bytes([23,67,89])*64)
            z.write_bytes(bytes([30])*64)
            value=subprocess.check_output([str(ENGINE),"8","8",str(rgb),str(z),str(out)])
            self.assertEqual(json.loads(value),{"amplitude":0,"mode":"model"})
            self.assertEqual(out.read_bytes(),bytes([128])*64)

    def test_edge_transition_remains_sharp(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            rgb,z,out=[root/x for x in ("rgb","z","out")]
            rgb.write_bytes((bytes([240,20,30])*10+bytes([10,40,220])*10)*10)
            z.write_bytes((bytes([20])*10+bytes([235])*10)*10)
            v=subprocess.check_output([str(ENGINE),"20","10",str(rgb),str(z),str(out)])
            self.assertGreater(json.loads(v)["amplitude"],0)
            self.assertLess(out.read_bytes()[109],45)
            self.assertGreater(out.read_bytes()[110],210)

class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.http=Http(("127.0.0.1",0),CardStore(Path(cls.temp.name),ENGINE,MODEL if MODEL.is_file() else None))
        cls.mode="model" if MODEL.is_file() else "demo"
        cls.thread=threading.Thread(target=cls.http.serve_forever,daemon=True)
        cls.thread.start()
        cls.url=f"http://127.0.0.1:{cls.http.server_port}"
    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown();cls.thread.join();cls.http.server_close();cls.temp.cleanup()

    def call(self, path, payload=None, headers=None):
        data=None if payload is None else json.dumps(payload).encode()
        h={} if payload is None else {"Content-Type":"application/json"}
        h.update(headers or {})
        req=urllib.request.Request(self.url+path,data,headers=h)
        try:
            r=urllib.request.urlopen(req,timeout=30)
        except urllib.error.HTTPError as e:
            r=e
        with r:
            return r.status,r.headers,r.read()

    def test_upload_share_revoke(self):
        encoded=base64.b64encode((ROOT/"assets"/"lake-demo.jpg").read_bytes()).decode()
        status,_,body=self.call("/api/cards",{"photo":encoded})
        self.assertEqual(status,201,body)
        result=json.loads(body)
        self.assertEqual(result["mode"],self.mode)
        self.assertEqual(self.call(result["path"])[0],200)
        path="/api/cards/"+result["path"].split("/")[-1]
        s,h,b=self.call(path)
        self.assertEqual(s,200)
        self.assertEqual(h["Cache-Control"],"no-store")
        card=json.loads(b)
        self.assertEqual(card["caption"],"")
        self.assertEqual(len(card["layers"]),4)
        self.assertEqual(card["mode"],"model")
        for item in card["layers"]:
            self.assertEqual(self.call(path+"/"+item["file"])[0],200)
        self.assertEqual(self.call(path+"/note",{"caption":"新明信片","location":""})[0],200)
        self.assertEqual(json.loads(self.call(path)[2])["caption"],"新明信片")
        for strength in (.2, .4, .65):
            self.assertEqual(self.call(path+"/settings", {"strength":strength,"soft":False})[0],200)
            settings = json.loads(self.call(path)[2])["settings"]
            self.assertEqual(settings, {"strength":strength,"soft":False})
        for invalid in (True, .1, 1, "0.4", None):
            self.assertEqual(self.call(path+"/settings", {"strength":invalid})[0],400)
        self.assertEqual(self.call(path+"/settings", {"strength":.4,"soft":"false"})[0],400)
        self.assertEqual(json.loads(self.call(path)[2])["settings"]["strength"], .65)
        self.assertEqual(json.loads(self.call(path)[2])["caption"],"新明信片")
        self.assertEqual(self.call(path+"/note",{"caption":"字"*121})[0],400)
        self.assertEqual(self.call("/api/desktop",{"id":"not-an-id"})[0],400)
        self.assertNotIn("delete_token",card)
        self.assertGreater(card["amplitude"],0)
        for name,format in (("photo.jpg","JPEG"),("depth.png","PNG")):
            s,h,b=self.call(path+"/"+name)
            self.assertEqual(s,200)
            with Image.open(io.BytesIO(b)) as im:
                self.assertEqual(im.format,format)
                self.assertEqual(len(im.getexif()),0)
                if format=="PNG":
                    lo,hi=im.getextrema()
                    self.assertGreater(hi-lo,120)
        self.assertEqual(self.call(path+"/revoke",{"token":"incorrect"})[0],403)
        self.assertEqual(self.call(path+"/revoke",{"token":result["delete_token"]})[0],200)
        self.assertEqual(self.call(result["path"])[0],404)
        self.assertEqual(self.call(path+"/depth.png")[0],404)

    def test_invalid_image_and_cross_origin(self):
        self.assertEqual(self.call("/api/cards",{"caption":"验证","photo":"bm90IGFuIGltYWdl"})[0],400)
        self.assertEqual(self.call("/api/cards",{"caption":"验证","sample":True},{"Origin":"https://example.invalid"})[0],403)
        self.assertEqual(self.call("/", headers={"Host":"example.invalid"})[0],403)

if __name__=="__main__":unittest.main(verbosity=2)
