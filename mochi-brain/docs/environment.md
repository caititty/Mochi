# 环境检查（2026-11-27，Asia/Shanghai）

| 项目 | 实际检查结果 | 本轮处理 |
|---|---|---|
| 系统 | macOS 26.5.1，Darwin arm64 | 本机运行，无容器 |
| Python 默认命令 | Python 3.13.5 | 未修改 |
| 已安装 Python 3.12 | `/opt/homebrew/bin/python3.12`，3.12.13 | 复用并实际验证 |
| 原有 `.venv` | Python 3.12.13，CAD 使用，存在 `requirements-cad.txt` | 未安装或修改其依赖 |
| uv | 0.12.22 | 复用，缓存放 Brain `.cache/uv` |
| SQLite | 3.51.3，实际创建 FTS5 虚拟表成功 | Phase 5 可用 |
| Node / npm | v16.20.2 / 8.19.4 | 前端阶段再核对构建工具要求；本轮未升级 |
| FFmpeg | PATH 中未找到 | 本轮不需要，未安装 |
| CPU / 内存详情 | 沙箱拒绝 `sysctl` 查询 | 不声称完成独立核验；用户说明设备为 M4 / 16 GB |
| 已有文件 | CAD / firmware / references / research 等 Body 资料 | 新建独立 Brain 子目录 |
| Brain 依赖 | Python 3.12 系统环境未发现 FastAPI 等所需包 | 仅安装到 Brain `.venv` |

未安装系统 Python/Node/FFmpeg，没有修改 shell 配置。常规网络沙箱下 PyPI DNS 失败；通过受控网络权限重试后成功下载 Python 依赖。未配置付费 API、部署本地模型或新增中间件。

实际安装版本见 `uv.lock`；测试报告记录本轮关键版本。项目声明 Python `>=3.11,<3.14`，当前仅对本机 3.12.13 作出已验证结论。

Phase 4（2026-11-28）继续复用 Python 3.12.13、既有 `.venv` 与本机 Node 22.22.1（`/opt/homebrew/opt/node@22/bin/node`）。SQLite 使用 Python 标准库；本阶段没有新增依赖，也没有改动上层 CAD 环境。

Phase 5（2026-11-29）只在 Brain 独立环境新增 faiss-cpu 1.16.0、NumPy 2.5.5、PyMuPDF 1.28.2、python-docx 1.2.0 及 lxml 6.2.0，锁定于 uv.lock。Node/npm 依赖保持不变。没有改动 CAD 环境、系统 Python、Node 或 shell 配置。

Phase 6（2026-11-29）没有新增依赖，复用 Python 3.12.13、Node 22.22.1 和原锁文件依赖集；项目版本为 0.6.0。完整评测在独立子进程/临时档案中执行，并强制 Mock。
