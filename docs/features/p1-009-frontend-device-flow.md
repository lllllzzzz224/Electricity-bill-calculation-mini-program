# P1-009 前端原型对齐多设备接口与拍照确认流程

## 目标
- 让静态原型页与后端 `P1-008/P1-006` 契约对齐，先保证功能闭环与可回溯。
- 明确“确认照片”与“提交识别”是两个动作，避免误触发 OCR 请求。

## 改动范围
- `backend/static/upload.html`
- `backend/static/processing.html`
- `backend/static/result.html`

## 上传页（upload）
### 设备输入编排
- 根据 `device_type` 动态切换输入项。
- `REFRIGERATOR`：`usage_mode=always_on`。
- `WASHING_MACHINE`：`usage_mode=cycles`，仅当 `cycles` 为正整数时提交 `cycles`。
- 其他设备：`usage_mode=hours`。
- `CUSTOM` 设备必须填写 `custom_device_name`。

### 拍照确认流程（P1-009C）
- 状态机：`idle -> preview -> ready -> submitting`。
- 点击“拍照取图”后：
1. 抓帧到 canvas
2. Promise 化 `toBlob`
3. 生成 `capturedBlob`
4. 展示静态预览图与大小提示
- 点击“确认使用照片”：
1. 不请求后端
2. 仅切到 `ready` 状态
3. 提示“照片已准备好，请补充电器信息”
- 点击“开始识别并计算”才请求 `/api/v1/prototype/estimate`。
- 点击“重新拍照”会清空 `capturedBlob` 与预览，恢复实时预览。
- 若选择相册文件，清空相机拍照态并进入 `ready`，不立即识别。

### 提交字段
- 基础字段：
`image`, `device_type`, `custom_device_name`, `hours_per_day`, `days`, `landlord_rate_yuan_per_kwh`, `usage_mode`, `roi_x`, `roi_y`, `roi_w`, `roi_h`
- 洗衣机可选字段：
`cycles`（仅正整数且仅洗衣机）
- 相机补充字段：
`image_source=camera`, `capture_width`, `capture_height`, `capture_mime=image/jpeg`, `capture_size_bytes`
- 相册补充字段：
`image_source=file`

## 处理中页（processing）
- 仅做中转查询：读取 `request_id`，请求 `/api/v1/prototype/result/{request_id}`，缓存后跳转结果页。

## 结果页（result）
- 展示字段：
`ocr_text`, `device_type`, `detected_device_type`, `device_mismatch_warning`, `algorithm_path`, `energy`, `bill`
- 交互优先级：
1. 若 `needs_user_input.field=cycles`，优先弹 cycles 输入
2. 否则若 `fallback_required=true`，弹手动功率输入
- 手动功率兜底接口：
`POST /api/v1/billing/simple`

## 验收口径（手测）
1. 拍照后可看到静态预览与“拍照已完成”提示。
2. 点“确认使用照片”后不跳转、不请求后端。
3. 可继续填写设备类型、使用参数、电价。
4. 点“开始识别并计算”后才进入 processing/result。
5. 洗衣机缺 `cycles` 时走 `needs_user_input` 交互。
6. 设备错配时可见 `device_mismatch_warning`。
7. 相册上传不会误用旧 `capturedBlob`。
