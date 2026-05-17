# 电费小程序（本地产品运行版）

当前分支目标是本地可稳定运行的 MVP，不继续扩展 OCR 模型与样本规则。

## 一条命令启动后端

在项目根目录执行：

```powershell
.\backend\start-local.cmd
```

首次使用前请先准备 Python 虚拟环境：

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
```

## 本地访问

- 上传页：`http://127.0.0.1:8790/prototype/upload.html`
- 结果页：由上传页自动跳转
- 健康检查：`http://127.0.0.1:8790/api/v1/health`

## 失败兜底说明

- 自动识别失败、字段缺失、算法无法应用时，结果页提供：
1. `重新上传图片`
2. `手动兜底计算`（输入功率继续出账单）

## 本地运行手册

详见：
- `backend/LOCAL_RUNBOOK.md`
- `docs/features/local-backend-validation.md`
