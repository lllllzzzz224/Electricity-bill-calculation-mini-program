# P1-010A Backend Contract Validation

## 测试时间
- 2026-05-11 18:58:32（本地）

## 启动命令
- 在 `backend/` 目录使用：
`.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8790 --workers 1`

说明：
- 验收脚本按同一命令拉起本地服务进行接口验证。
- 另外使用 `OCR_MOCK_TEXT` 拉起了两个隔离实例（8791/8792），仅用于稳定复现“洗衣机缺 cycles”和“OCR 失败 fallback”场景，不涉及新功能改造。

## pytest 结果
- 命令：
`.\backend\.venv\Scripts\python -m pytest backend\tests -q`
- 结果：
`18 passed in 0.60s`

## 接口请求/响应摘要

### 1. GET /api/v1/health
- 请求：`GET /api/v1/health`
- 响应：`200`
- 关键字段：
1. `success=true`
2. `ocr_ready=true`
3. `supported_device_types` / `allowed_usage_modes` 存在

### 2. POST /api/v1/prototype/estimate

#### 2.1 非法 device_type
- 请求：`device_type=UNKNOWN_DEVICE` + 正常图片
- 响应：`200`
- 结果：`error_code=INVALID_DEVICE_TYPE`

#### 2.2 非法 usage_mode
- 请求：`usage_mode=bad_mode` + 正常图片
- 响应：`200`
- 结果：`error_code=INVALID_USAGE_INPUT`

#### 2.3 cycles="" 不触发 422
- 请求：`device_type=REFRIGERATOR`，`cycles=""` + 正常图片
- 响应：`200`（非 422）
- 结果：通过契约验证（空字符串已被兼容解析）

#### 2.4 洗衣机缺 cycles 返回 needs_user_input
- 请求（mock OCR 实例 8791）：`device_type=WASHING_MACHINE`，`usage_mode=cycles`，不传 cycles
- 响应：`200`
- 结果：
1. `error_code=NEEDS_USER_INPUT`
2. `fallback_required=true`
3. `needs_user_input.field=cycles`

#### 2.5 图片过大
- 请求：`image > MAX_IMAGE_BYTES`（6MB+）
- 响应：`200`
- 结果：`error_code=IMAGE_TOO_LARGE`

#### 2.6 OCR 失败 fallback（不出现 500）
- 请求（mock OCR 实例 8792）：`OCR_MOCK_TEXT=random text without any power field`
- 响应：`200`
- 结果：
1. `success=false`
2. `error_code=POWER_NOT_FOUND`
3. `fallback_required=true`
4. 无 500

#### 2.7 正常识别 + camera 元数据观测
- 请求：`image_source=camera` + `capture_mime/capture_width/capture_height/capture_size_bytes`
- 响应：`200`
- 结果：
1. `success=true`
2. `energy`、`bill` 返回正常
3. `observability.image_source=camera`

### 3. POST /api/v1/billing/simple
- 请求：`power_w=1200,hours_per_day=2,days=30,rate=1.5,device_type=CUSTOM`
- 响应：`200`
- 结果：`success=true`，`algorithm_path=manual`，`energy`/`bill` 正常

### 4. GET /api/v1/prototype/result/{request_id}
- 请求：查询上一步 `estimate` 的 `request_id=ocr-315d6ea767`
- 响应：`200`
- 结果：`data` 中存在：
1. `ocr_text`
2. `energy`
3. `bill`
4. `observability`

## 发现的问题
- 未发现阻断本轮验收的问题。
- 说明项：
1. `cycles=""` 验收使用真实图片时，因样本设备语义冲突可能返回 `DEVICE_MISMATCH`，但状态码仍为 `200`，且不再出现 422，符合本任务要求。
2. “洗衣机缺 cycles”与“OCR 失败 fallback”已通过 mock OCR 隔离实例稳定复现并通过契约校验。

## 是否阻断上云
- 结论：**不阻断上云（No Blocker）**。
- 当前后端契约在本地验收通过，可进入下一阶段联调/部署验证。
