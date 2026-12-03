"""Own one wallpaper host and exchange state through atomic local JSON files."""
import json
import os
from pathlib import Path
import subprocess
import threading


class DesktopBridge:
    def __init__(self, root: Path, data: Path):
        self.root = root
        self.state = data / 'desktop-state.json'
        self.process = None
        self.lock = threading.Lock()

    def _write(self, value):
        temp = self.state.with_suffix('.tmp')
        temp.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')
        os.replace(temp, self.state)

    def status(self):
        try:
            value = json.loads(Path(str(self.state) + '.status.json').read_text(encoding='utf-8-sig'))
        except (OSError, ValueError):
            value = {'running': False, 'ready': False}
        if self.process and self.process.poll() is not None:
            value['running'] = False
        return value

    def start(self, url):
        with self.lock:
            self._write({'url': url, 'stop': False, 'owner_pid': os.getpid()})
            if not self.process or self.process.poll() is not None:
                executable = self.root / 'desktop' / 'SceneWindow.exe'
                if not executable.is_file():
                    raise RuntimeError('桌面程序不存在，请使用完整 Windows 交付包。')
                self.process = subprocess.Popen(
                    [str(executable), '--url', url, '--state', str(self.state)],
                    cwd=executable.parent,
                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
                )
        return {'starting': True, 'url': url}

    def stop(self):
        with self.lock:
            self._write({'stop': True})
        return {'stopping': True}
