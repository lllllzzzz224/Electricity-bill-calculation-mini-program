# Prototype：链路闭环验证

目标：先验证技术链路闭环，不做复杂 UI。

## 页面与链路

1. 上传测试页：`/prototype/upload.html`
- 拍照或选图
- 传给后端 `/api/prototype/upload`

2. 后端中转站：`src/prototype/server.ts`
- 接收图片
- 调用 `scripts/paddle_ocr_runner.py`
- 解析功率数字并打印日志

3. 计算反馈页：`/prototype/result.html?id=...`
- 拉取后端结果
- 使用一口价模式展示电费区间

## 运行

1. 安装依赖
- `npm.cmd install`

2. 编译
- `npm.cmd run build`

3. 启动
- `npm.cmd run start:prototype`

4. 打开
- `http://localhost:8787/prototype/upload.html`

## PaddleOCR 依赖

本原型通过 Python 调用 `paddleocr`：

- `python -m pip install paddleocr paddlepaddle`

如果当前机器还没装 PaddleOCR，可先用环境变量验证闭环：

- `set PADDLE_OCR_MOCK_TEXT=额定功率 1200W`

然后再启动服务并上传图片，服务会走 mock 文本完成链路。

