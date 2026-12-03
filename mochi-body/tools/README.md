# 项目内工具

KiCad 10.0.8已按本次用户授权放在`mochi-body/tools/kicad/`。未复制到`/Applications`，未修改系统Python、签名、Gatekeeper设置或Brain。安装包与应用约占数GB，均被Body的`.gitignore`排除。

- 官方macOS入口：[KiCad下载](https://www.kicad.org/download/macos/)。
- 本地CLI：`tools/kicad/KiCad.app/Contents/MacOS/kicad-cli`。
- 已下载的官方DMG：`tools/kicad/downloads/kicad-unified-universal-10.0.8.dmg`。
- 版本、SHA256及签名核验：[记录](../reports/b22/kicad_environment.json)。DMG SHA256与官方GitHub release asset digest一致；CLI及完整bundle的只读签名校验通过。安装卷已卸载。
- 配置与缓存：`.cache/kicad/`、`.cache/`，由检查脚本局部设置，不修改系统PATH。

从Body目录运行：

```sh
.venv/bin/python scripts/build_kicad_power_B22.py
.venv/bin/python scripts/run_kicad_power_checks_B22.py
```

原生CLI操作顺序执行，避免KiCad实例锁冲突。脚本不下载软件，也不消除/豁免ERC违规；它会记录实际ERC退出码5及未关闭警告。默认关闭的四类附加检查已提升为warning；设置依据见[KiCad 10.0.8源码](https://github.com/KiCad/kicad-source-mirror/blob/10.0.8/eeschema/erc/erc_settings.cpp)。网表一致性通过只说明生成过程中没有改变所声明的引脚连接。

原生SVG的PNG预览使用本机已有Codex Node/Sharp，不新增依赖。当前宿主可执行：

```sh
NODE_PATH=/Users/kkie/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules /Users/kkie/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node scripts/render_kicad_previews_B22.cjs
```

换机器时需使用其已有Node/Sharp环境；缺失软件仍需先取得安装许可。原生SVG和可编辑原理图不依赖PNG预览环境。当前未安装SPICE、Blender或FreeCAD；本轮没有进行模拟电路仿真或硬件测量。

## 已授权的 ESP-IDF 与 Wokwi CLI（隔离安装）

2026-11-30 已获用户授权，在 `mochi-body/tools/` 内完成以下工具链隔离安装（均被 `.gitignore` 排除，未改动系统全局 PATH 或 `mochi-brain/`）：

- **ESP-IDF `v5.4.5`**：`tools/esp-idf/esp-idf-v5.4.5/`（官方预打包 ZIP 归档位于 `tools/esp-idf/downloads/esp-idf-v5.4.5.zip`）
- **ESP32-S3 交叉编译链 / CMake / Ninja / 独立 Python 环境**：`tools/espressif/`（通过 `IDF_TOOLS_PATH` 隔离）
- **Wokwi CLI `v0.29.1`**：`tools/wokwi/wokwi-cli`（macOS arm64 单文件二进制）
- 版本与 SHA256 记录：[toolchain_environment.json](../reports/body_firmware_B5/toolchain_environment.json)
- 构建与校验入口：`.venv/bin/python scripts/build_and_check_esp32s3_B5.py`（Wokwi 云端仿真需用户自行配置 `WOKWI_CLI_TOKEN`）

B2.3b当前工程生成及检查使用`build_kicad_power_B23b.py`、`run_kicad_power_checks_B23b.py`。原生预览输出到`output/electronics/kicad_B23b/`，PNG可使用相同已有运行时渲染：

```sh
NODE_PATH=/Users/kkie/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules /Users/kkie/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node scripts/render_kicad_previews_B22.cjs output/electronics/kicad_B23b
```

正常接线场景中7处虚拟电源标记只表达供电假设，不能作为线缆连续性、断线保护或电流能力证据；相关约化模型的假设与限制见[B2.3b报告](../reports/B23b_continuity_review.md)。
