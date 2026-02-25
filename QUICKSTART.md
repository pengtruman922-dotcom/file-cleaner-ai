# 文件清理助手 - 快速开始指南

## MVP 版本已完成！🎉

### 功能清单

✅ 6大预设场景
- 下载文件夹清理
- 桌面整理
- 重复文件查找
- 大文件清理
- 项目归档
- 临时文件清理

✅ 安全机制
- 命令白名单
- 用户确认
- 操作日志

✅ 简洁界面
- 对话式交互
- 快捷场景按钮
- 实时反馈

### 快速启动

#### 1. 安装依赖

```bash
cd backend
pip install -r requirements.txt
```

#### 2. 启动后端

```bash
# Windows
start_backend.bat

# 或手动启动
cd backend
python main.py
```

后端将运行在 http://127.0.0.1:8091

#### 3. 打开前端

直接用浏览器打开：
```
frontend/index.html
```

### 使用方法

1. **快捷场景**：点击顶部的6个场景按钮
2. **查看建议**：AI 会扫描并给出整理建议
3. **确认执行**：点击"执行整理"按钮
4. **查看结果**：查看操作摘要

### 配置 AI 模型（可选）

如果要使用 AI 对话功能，需要配置模型：

```bash
# 使用 curl 或 Postman 发送配置
curl -X POST http://127.0.0.1:8091/api/config/model \
  -H "Content-Type: application/json" \
  -d '{
    "provider": "openai",
    "api_key": "your-api-key",
    "model_name": "gpt-4"
  }'
```

或使用自定义模型：

```json
{
  "provider": "custom",
  "api_url": "https://your-api-endpoint.com/v1",
  "api_key": "your-key",
  "model_name": "qwen-max"
}
```

### 项目结构

```
file-cleaner-ai/
├── backend/
│   ├── main.py              # FastAPI 主入口
│   ├── scanner/
│   │   └── scenarios.py     # 6大场景扫描逻辑
│   ├── ai/
│   │   └── chat_handler.py  # AI 对话处理
│   └── executor/
│       └── runner.py         # 安全执行器
├── frontend/
│   └── index.html           # 单页面应用
└── README.md
```

### 下一步计划

- [ ] 完善 AI 对话功能
- [ ] 添加任务历史记录
- [ ] 支持自定义规则
- [ ] 打包成桌面应用（Electron）
- [ ] 添加文件内容读取（Level 2/3）
- [ ] 多模态支持（图片识别）

### 注意事项

⚠️ **安全提示**：
- 首次使用建议在测试目录试用
- 重要文件请先备份
- 删除操作不可恢复（未来会添加回收站功能）

### 技术支持

遇到问题？
1. 检查后端是否正常运行（访问 http://127.0.0.1:8091）
2. 查看浏览器控制台错误信息
3. 检查 Python 依赖是否完整安装

---

**MVP 版本 v0.1.0** - 2026-02-24
