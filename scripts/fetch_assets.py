"""Restore pinned model and Windows WebView2 build dependencies.

The application itself does not download user photos or send them externally.
This setup-only script fetches public dependencies over HTTPS.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import os
from pathlib import Path
import shutil
import tempfile
from urllib.request import Request, urlopen
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MODEL_URL = (
    'https://huggingface.co/onnx-community/depth-anything-v2-small/resolve/'
    '4472b7362082ad9968fee890ca0f1e5aca36b93d/onnx/model_quantized.onnx'
)
MODEL_SHA256 = 'fcf51f1b230362b28690bb9d1809bf0431f29cad20534e3f589bd7285547f20d'
SDK_VERSION = '1.0.4370.26'
SDK_URL = (
    'https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/'
    + SDK_VERSION + '/microsoft.web.webview2.' + SDK_VERSION + '.nupkg'
)
SDK_FILES = {
    'lib/net462/Microsoft.Web.WebView2.Core.dll': 'Microsoft.Web.WebView2.Core.dll',
    'lib/net462/Microsoft.Web.WebView2.WinForms.dll': 'Microsoft.Web.WebView2.WinForms.dll',
    'runtimes/win-x64/native/WebView2Loader.dll': 'WebView2Loader.dll',
}


def download(url: str, target: Path, expected_sha256: str | None = None) -> None:
    if target.is_file() and expected_sha256:
        actual = hashlib.sha256(target.read_bytes()).hexdigest()
        if actual == expected_sha256:
            print('Verified existing ' + str(target.relative_to(ROOT)))
            return
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix='.download-', dir=target.parent)
    temporary = Path(temporary_name)
    try:
        digest = hashlib.sha256()
        request = Request(url, headers={'User-Agent': 'PhotoMoving-source-setup/1.0'})
        with os.fdopen(descriptor, 'wb') as output, urlopen(request, timeout=90) as response:
            while block := response.read(1024 * 1024):
                output.write(block)
                digest.update(block)
        if expected_sha256 and digest.hexdigest() != expected_sha256:
            raise ValueError('SHA-256 mismatch for ' + target.name)
        os.replace(temporary, target)
        print('Restored ' + str(target.relative_to(ROOT)))
    finally:
        temporary.unlink(missing_ok=True)


def restore_model() -> None:
    download(MODEL_URL, ROOT / 'model' / 'depth-small.onnx', MODEL_SHA256)


def restore_sdk() -> None:
    directory = ROOT / 'desktop'
    package = directory / '.webview2-sdk.nupkg'
    try:
        download(SDK_URL, package)
        with zipfile.ZipFile(package) as archive:
            for source, destination in SDK_FILES.items():
                if source not in archive.namelist():
                    raise ValueError('Pinned SDK does not contain ' + source)
            for source, destination in SDK_FILES.items():
                temporary = directory / (destination + '.tmp')
                with archive.open(source) as incoming, temporary.open('wb') as outgoing:
                    shutil.copyfileobj(incoming, outgoing)
                os.replace(temporary, directory / destination)
                print('Restored desktop/' + destination)
    finally:
        package.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model-only', action='store_true')
    parser.add_argument('--sdk-only', action='store_true')
    args = parser.parse_args()
    if args.model_only and args.sdk_only:
        parser.error('Choose only one of --model-only and --sdk-only.')
    if not args.sdk_only:
        restore_model()
    if not args.model_only and (os.name == 'nt' or args.sdk_only):
        restore_sdk()


if __name__ == '__main__':
    main()
