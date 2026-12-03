# 环境核查与安装记录

2026-11-27，macOS arm64。本轮先完成只读环境核查后才开始建模。

初始状态：系统路径Python3.13.5可用，现有NumPy/Matplotlib/Pillow可用；没有发现FreeCAD、CadQuery、Blender、OpenSCAD桌面应用/命令，也没有发现Arduino CLI、PlatformIO或Wokwi CLI。另发现现有Homebrew Python3.12及uv可供项目隔离环境使用。

用户明确同意“仅安装项目内CadQuery环境”后，使用现有Python3.12.13创建`.venv`，安装CadQuery2.6.1、cadquery-ocp7.8.1.1.post1及其依赖。没有安装桌面应用、没有修改系统Python或系统配置。安装缓存限于项目`.cache/uv`，运行缓存限于项目`.cache`/`tmp`。安装包实际版本见`requirements-cad.lock.txt`。

规格书读取复用了Codex现有PDF运行时与Poppler，没有额外安装PDF软件。Python默认CA路径不能完成下载时改用系统curl，保持TLS证书验证；错误的非PDF响应已丢弃并记录失败。Poppler的Fontconfig路径问题通过项目`tmp/pdf/fonts.conf`及项目缓存处理，没有修改全局字体配置。

最终环境的机器可读信息见`environment.json`。CadQuery试运行生成10mm立方体，有效性与1000mm³体积检查成功。全部项目模型的导出/重新导入及STL网格检查另见`export_verification.json`，不能将这些软件运行检查写成硬件设计通过。
