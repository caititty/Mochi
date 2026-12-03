# Mochi 麻薯

项目拆分为两个独立子项目：

| 子项目 | 职责 | 入口 |
|---|---|---|
| `mochi-brain/` | AI大脑、语音与模型、情感/记忆/RAG、Brain评测 | [Brain说明](mochi-brain/README.md) |
| `mochi-body/` | 身体CAD、机械/电路/电池/热设计、ESP32固件、无线接口及Body测试 | [Body说明](mochi-body/README.md)、[阶段进度](mochi-body/reports/phase_status.md) |
| `references/` | 原始产品外观与约束，共享只读基准 | [设计说明](references/README_设计说明.txt) |

当前Body工程入口：[阶段与缺口](mochi-body/reports/phase_status.md)、[虚拟样机评审](mochi-body/output/WIRELESS_REVIEW.html)。

Brain与Body通过明确版本的通信契约对接，各自拥有代码、环境和测试。Body负责本地硬件安全权威；Brain只发送受约束的意图。联调进度独立记录，不把一侧的Mock或测试通过算成另一侧已经实现。

原先根目录的CAD、硬件、固件、报告和输出已归入`mochi-body/`；`mochi-body/references`是指向共享原图的相对符号链接。两边的`.venv`、缓存与临时文件分别归各自子项目维护。本轮整理未移动或编辑`mochi-brain/`；其独立开发中发生的变更不会被Body检查回滚或覆盖。
