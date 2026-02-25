# 文件清理助手 AI

基于 AI 大模型的智能文件清理和整理工具

## 功能特性

- 🤖 AI 智能对话，自然语言交互
- 📦 6大预设场景：下载清理、桌面整理、重复文件、大文件、项目归档、临时文件
- 🔒 安全机制：命令白名单 + 用户确认
- 📊 任务记录和简单报告
- ⚙️ 自定义模型配置（URL + Key）

## 技术栈

- 前端：Electron + React
- 后端：Python FastAPI
- AI：支持 OpenAI / 自定义模型
- 数据：SQLite

## 快速开始

```bash
# 安装依赖
cd backend && pip install -r requirements.txt
cd frontend && npm install

# 启动后端
cd backend && python main.py

# 启动前端
cd frontend && npm start
```

## 项目结构

```
file-cleaner-ai/
├── backend/           # Python 后端
│   ├── main.py       # FastAPI 入口
│   ├── ai/           # AI 模块
│   ├── scanner/      # 文件扫描
│   ├── executor/     # 命令执行
│   └── rules/        # 规则引擎
├── frontend/         # Electron 前端
│   ├── src/
│   │   ├── App.jsx
│   │   └── components/
│   └── public/
└── README.md
```
