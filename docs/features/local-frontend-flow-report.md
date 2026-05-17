# P1-010C Frontend Flow Validation Report

Date: 2026-05-11  
Task: `P1-010C-frontend-flow-validation`

## 浏览器环境
- 目标页面：
1. `/prototype/upload.html`
2. `/prototype/processing.html`
3. `/prototype/result.html`
- 自动化执行环境：
1. `mcp__chrome_devtools__`（尝试用于本地浏览器自动化）
2. 本地 Python HTTP 回归脚本（启动 `uvicorn` 后请求接口）
- 环境限制说明：
`mcp__chrome_devtools__` 访问 `http://127.0.0.1:8790` 持续返回 `ERR_CONNECTION_REFUSED`（工具侧网络隔离），因此本报告采用“接口实测 + 前端代码路径核对”完成验收。

## 验收结果总览

| 路径 | 结果 | 说明 |
|---|---|---|
| 1. 相册上传 -> 空调 -> 开始识别 -> 结果显示 algorithm_path/energy/bill | 通过 | 接口返回 `algorithm_path=algorithm1`，`energy` 与 `bill` 均存在。 |
| 2. 相册上传 -> 冰箱 -> `usage_mode=always_on` -> 结果不依赖 hours_per_day | 部分通过 | 两组请求(`hours=1/24`)都返回同一错误 `daily kwh not found in OCR text`，未拿到可比较样本；前端 `usage_mode=always_on` 提交逻辑已核对通过。 |
| 3. 相册上传 -> 洗衣机 -> 不填 cycles -> 结果页弹 cycles 输入 | 部分通过 | 当前测试图未识别到洗衣机关键字段，后端返回 `kwh per cycle not found`，未触发 `needs_user_input=cycles`；result 页优先判断 `needs_user_input.field==='cycles'` 的代码路径存在。 |
| 4. 相册上传 -> 洗衣机 -> 填 cycles -> 正常计算 | 失败（样本不足） | 同一原因：测试图不含洗衣机每次耗电字段，后端无法进入计算分支。 |
| 5. 摄像头打开 -> 拍照 -> 预览 -> 确认使用照片 -> 补充参数 -> 开始识别 | 部分通过 | 前端状态机与事件绑定已核对；自动化浏览器受限，未完成真实摄像头设备级验证。 |
| 6. 摄像头拍照后 -> 重新拍照 -> 使用新照片 | 部分通过 | `retake` 会清空旧 `capturedBlob` 与预览，逻辑通过代码核对；未完成真实摄像头端到端。 |
| 7. 拍照后选择相册文件 -> 不误用旧 capturedBlob | 通过（代码路径） | `imageInput.change` 触发 `clearCapturedImage()`，旧 blob 被清空。 |
| 8. OCR 失败 -> 手动输入功率 -> `billing/simple` 闭环 | 通过 | `POST /api/v1/billing/simple` 实测 `success=true`，返回 `algorithm_path=manual` 与 `energy/bill`。 |
| 9. 设备错配 -> result 显示 `device_mismatch_warning` | 未验证 | 现有样本未触发错配，接口返回 `detected_device_type=null`。 |

## 关键检查项

### 1) FormData 不提交 `cycles=""`
- 代码核对：`upload.html` 仅在 `device_type==="WASHING_MACHINE"` 且 `cycles` 为正整数时 append `cycles`。
- 结论：通过。

### 2) camera 上传包含 capture 元数据
- 接口实测（直接提交 camera 字段）：
`observability` 中存在：
`image_source=camera`, `upload_size_bytes`, `capture_width`, `capture_height`, `capture_mime`, `capture_size_bytes`。
- 结论：通过。

### 3) “确认使用照片”不直接调用 estimate
- 代码核对：`uploadCapturedBtn` 监听器仅做状态切换与提示，不调用 `submitEstimate/fetch`。
- 结论：通过。

### 4) 只有“开始识别并计算”才调用 estimate
- 代码核对：仅 `submitBtn` 绑定 `submitEstimate()`，该函数内调用 `/api/v1/prototype/estimate`。
- 结论：通过。

### 5) result 页区分 `needs_user_input` 与 `fallback_required`
- 代码核对：
1. `shouldAskCycles(data) => data?.needs_user_input?.field === "cycles"`
2. `shouldAskManualPower(data) => fallback_required && !shouldAskCycles(data)`
- 结论：通过。

## 失败或阻塞详情
- 自动化浏览器阻塞：
`mcp__chrome_devtools__.new_page("http://127.0.0.1:8790/...")` 返回 `ERR_CONNECTION_REFUSED`，无法在该工具内执行真实前端点击与摄像头权限流。
- 样本阻塞：
当前用于接口实测的图片未覆盖“冰箱日耗电字段”“洗衣机每次耗电字段”“设备错配”触发条件，导致路径 2/3/4/9 只能部分验证。

## 前端是否阻断上云
- 结论：**不构成硬阻断，但存在发布前必做人工冒烟项。**
- 必做人工冒烟（真机/本机浏览器）：
1. 路径 5/6 的真实摄像头交互与二次拍照覆盖。
2. 路径 2/3/4/9 使用对应设备真实样本完成验证。
3. result 页在 `needs_user_input=cycles` 与 `fallback_required=true` 两类分支下的弹窗优先级确认。
