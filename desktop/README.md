# AI邪修视频提示词优化器 · Electron

Python/Tk 桌面端的 Electron + React + TypeScript 重构版本。

## 架构

- `src/main.ts`：Electron 主进程，负责文件、网络、历史记录、设置和系统加密凭据。
- `src/preload.ts`：通过 `contextBridge` 暴露有限的类型化接口。
- `src/renderer.tsx`：React 渲染层，不启用 Node.js，不直接读取文件或 API Key 存储。
- `src/shared`：模式规则、提示词构建、输入输出契约和纯函数测试。

应用继续读取原 Python 版的数据目录：

```text
%APPDATA%\MiniMaxH3PromptStudio\
```

历史记录和设置可以直接兼容；记住的 API Key 使用 Electron `safeStorage` 重新加密保存。

## 开发

```powershell
npm install
npm start
```

## 校验

```powershell
npm run typecheck
npm run lint
npm test
npm run package
```

`npm run package` 首次执行需要从 GitHub 下载对应平台的 Electron 运行时。
