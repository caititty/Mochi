# 虚拟麻薯模拟器

Phase 2–3 已实现 React + TypeScript + SVG 网页模拟器，经 `/ws/device` 连接 Brain。文本、触摸、动作请求和遥测均走正常设备事件入口；表情、状态和摇尾动画由后端下行指令驱动。

从项目根目录执行：

```bash
sh scripts/simulator.sh install   # 首次从 package-lock.json 安装，已有依赖可跳过
sh scripts/simulator.sh build
.venv/bin/mochi serve --config config/default.yaml
```

打开 <http://127.0.0.1:8000/>。构建产物位于 `simulator/dist/`（不提交），由 FastAPI 同源提供；运行已构建页面不需要 Node。

前端开发可另开终端运行 `sh scripts/simulator.sh dev`，后端保持在 8000；Vite 将 `/api` 和 `/ws` 代理到后端。默认系统 Node 16 不适合此构建，脚本会优先复用本机现有 Homebrew Node 22；其他机器应自行选择 Node >=22.12 的现有环境。依赖安装只写入本目录的 `node_modules/` 和 `.cache/`。

`src/useDevice.ts` 管理注册、WebSocket、退避重连和聊天轮次；`src/Mochi.tsx` 是参考原始外观特征独立绘制的 SVG；`src/App.tsx` 提供陪伴、设备、记录三页。所有聊天正文仅在页面内存保留，协议记录仅含元数据，未保存票据或密钥。

Phase 3 已增加流式文字、语音夹具、按需麦克风采集、PCM 播放与打断。点击“测试语音夹具”无需麦克风权限，Mock 返回固定转写与静音输出。麦克风只在点击后请求权限，真实声学效果尚未验收。Phase 4 已增加「情绪与人格」页面、连续变量、人格编辑、场景/勿扰、空闲快进与动作队列显示；Phase 5 已增加记忆确认/修改/删除、原始会话、知识库导入/更新/引用与持久提醒。详见 ../docs/phase5.md。
