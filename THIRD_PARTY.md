# 第三方组件

## Depth Anything V2 Small

原始项目为 [Depth Anything V2](https://github.com/DepthAnything/Depth-Anything-V2)。本项目使用 Small 的 INT8 ONNX 导出，许可为 Apache-2.0，许可原文保存在 `model/LICENSE-Apache-2.0.txt`。

- 导出仓库 [onnx-community/depth-anything-v2-small](https://huggingface.co/onnx-community/depth-anything-v2-small/tree/4472b7362082ad9968fee890ca0f1e5aca36b93d)
- 固定提交 `4472b7362082ad9968fee890ca0f1e5aca36b93d`
- 原文件 `onnx/model_quantized.onnx`
- 本地文件 `model/depth-small.onnx`
- SHA-256 `fcf51f1b230362b28690bb9d1809bf0431f29cad20534e3f589bd7285547f20d`

权重通过 `scripts/fetch_assets.py` 下载并校验，不提交到 Git。

## Microsoft WebView2

Windows 宿主使用 [Microsoft.Web.WebView2 1.0.4370.26](https://www.nuget.org/packages/Microsoft.Web.WebView2/1.0.4370.26)。SDK 许可原文保存在 `desktop/LICENSE.txt`。设置脚本从固定版本 NuGet 包恢复托管 DLL 和 x64 loader，再调用 .NET Framework C# 编译器构建。SDK 二进制不提交到 Git。

WebView2 Runtime 由 Windows 环境提供，可从 [微软官方页面](https://developer.microsoft.com/microsoft-edge/webview2/)安装。

## Python 图像与推理依赖

固定版本见 `requirements-model.txt` 与 `requirements.txt`。Python 环境由用户设置，运行库不提交至本仓库。

- [Pillow](https://python-pillow.org/)
- [NumPy](https://numpy.org/)
- [ONNX Runtime](https://onnxruntime.ai/)
- [opencv-python-headless](https://github.com/opencv/opencv-python)

OpenCV 提供传统补洞、形态学与缩放操作。安装包中的 `cv2/LICENSE.txt` 和 `LICENSE-3RD-PARTY.txt` 说明其许可与所含依赖。

示例照片的作者、处理情况和许可见 `assets/SOURCES.md`。
