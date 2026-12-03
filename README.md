# 景窗 · PhotoMoving

将一张静态照片生成随鼠标产生相对位移的景深壁纸。照片先在本机估计深度，生成分层纹理与遮挡背景，随后使用 WebGL 预览，并通过 Windows 原生桌面宿主在桌面图标后显示。

主流程是选择照片、生成、选择视差档位、设置为桌面。无需填写旅行信息、留言或手工抠图。可选明信片与移焦位于更多选项中。

## 源码版运行

本仓库保存可审阅源码和必要许可文件。首次设置会下载模型、WebView2 SDK 并安装 Python 依赖，日常推理和照片处理在本机执行。

建议使用 Windows 11 x64 和 Python 3.13。依赖要求 Python 3.12 或更高版本。还需要 C++17 编译器、.NET Framework 4.x 及 Microsoft Edge WebView2 Runtime。

Windows 可安装 Visual Studio Build Tools 的“使用 C++ 的桌面开发”，然后在 **Developer PowerShell for VS** 中运行以下命令，让 `cl.exe` 可被找到。

```powershell
git clone https://github.com/sevenmiles666/photomoving.git
cd photomoving
powershell -ExecutionPolicy Bypass -File scripts/setup_windows.ps1
```

如果 `python` 指向了其他版本，可指定 Python 3.13 的完整路径。

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup_windows.ps1 -Python "C:\Path\To\Python313\python.exe"
```

设置完成后双击 `Start-Windows.cmd`，或运行下面的命令。

```powershell
.\.venv\Scripts\python.exe launch.py
```

浏览器会打开本机制作页。选择 JPEG、PNG 或 WebP，生成后移动鼠标预览，选择适合照片的视差档位，再按“设为桌面壁纸”。关闭浏览器不会删除已保存作品。

退出壁纸可使用网页“退出桌面壁纸”，或系统托盘景窗菜单“退出并还原桌面”。停止本机服务时会通知壁纸宿主退出。壁纸窗口销毁后显现原桌面。

WebView2 Runtime 下载地址为 [微软官方 WebView2 页面](https://developer.microsoft.com/microsoft-edge/webview2/)。SDK 的构建依赖由设置脚本恢复，Runtime 则由 Windows 环境提供。

## 手动设置

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-model.txt
.\.venv\Scripts\python.exe scripts/fetch_assets.py
.\.venv\Scripts\python.exe build.py
powershell -ExecutionPolicy Bypass -File desktop/build.ps1
.\.venv\Scripts\python.exe launch.py
```

`build.py` 支持 MSVC、MinGW g++ 或 clang++。在 Linux/macOS 上也可以构建图像处理程序和运行本机网页预览，Windows 桌面宿主只面向 Windows。

## 实现结构

| 路径 | 职责 |
| --- | --- |
| `model.py` | 用 ONNX Runtime 执行 Depth Anything V2 Small INT8 CPU 推理 |
| `src/depth.cpp` | C++17 深度归一化、保边处理、幅度建议与平坦输入判定 |
| `layers.py` | 建立四层素材，以 OpenCV 传统 Telea 补洞生成被遮挡背景 |
| `web/parallax.js` | 分层纹理、相对位移、选焦和前景柔焦 |
| `web/scene.js` | 鼠标/触屏、缓动、回中和减少动态效果 |
| `web/create.js` | 上传、作品管理、预览控制和桌面设置 |
| `server.py` | 本机 HTTP API、输入校验与作品保存 |
| `desktop_bridge.py` | 原子 JSON 控制桌面宿主、切换与退出 |
| `desktop/SceneWindow.cs` | WinForms/WebView2 原生宿主和全局鼠标输入 |

作品保存在 `data/` 中，默认服务只监听 `127.0.0.1`。模型权重、Python 运行库、构建输出、用户照片、桌面截图和本机测试状态均由 `.gitignore` 排除。

## 三档景深强度

| 档位 | 相对上一版标准幅度 | 用途 |
| --- | --- | --- |
| 微动 | 20% | 轻微、克制的鼠标跟随 |
| 自然（默认） | 40% | 日常桌面观看 |
| 增强 | 65% | 希望层次更明显时使用 |

选择会随作品保存在本机。刷新、重新打开作品和独立预览恢复相同设置，正在运行的同一张桌面壁纸也会同步更新。

## 源码压缩包

需要完整源码文件时，可以下载 [photomoving-source.zip](archives/photomoving-source.zip)。压缩包对应的源码提交记录在同目录的 SOURCE.txt 中。首次运行仍需按本文步骤安装依赖并构建。

## 测试

完成设置后运行模型与接口测试。

```powershell
.\.venv\Scripts\python.exe -B tests/test_flow.py
```

`tests/test_browser.py` 是可选 Playwright 检查，需要额外安装 Playwright，并先启动本机服务。可通过 `SCENE_BROWSER_URL` 和 `SCENE_EDGE` 指定服务地址及 Edge 可执行文件。运行它不会设置桌面壁纸。

## 模型与依赖来源

模型下载固定到 ONNX 导出提交，下载后验证 SHA-256。具体来源、许可与依赖见 [THIRD_PARTY.md](THIRD_PARTY.md)。示例湖景采用 CC0 实拍照片，来源见 [assets/SOURCES.md](assets/SOURCES.md)。仓库未给自有项目源码另行添加开源许可证，第三方文件遵循其各自许可。

## 使用边界

单张照片没有被完全遮挡区域的真实内容，邻域补色存在近似。较强视差、发丝、细枝、透明和反射物体可能出现局部边缘问题。降级判断采用深度与纹理启发式统计，未作为校准的模型置信度。

已在 Windows 11 的单个主显示器验证桌面挂载、全局鼠标跟随、切换和退出还原。多显示器、其他显示缩放和手机真机尚未系统验收。支持上传插画，但二次元图集尚未专项验收，也未实现人物眨眼、口型或头发自主动画。原照片虚焦的主体不会因此恢复清晰。
