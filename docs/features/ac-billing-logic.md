# Feature: 空调计费算法（专用）

## 适用范围
- 仅用于空调铭牌识别后的电费估算。
- 对冰箱等非空调标签（如 `GB12021.2`、`kWh/24h`）不进入空调算法。

## 后端链路（当前实现）
`OCR -> TextLine(bbox/conf) -> 字段候选评分 -> 算法路由 -> 计费`

### 1) OCR层（`backend/app/ocr.py`）
- 仅负责文本和坐标提取，不做业务字段解释。
- 输出 `TextLine`：`text / confidence / bbox / cx / cy / h`。

### 2) 轻量KIE层（`backend/app/field_candidates.py`）
- 规则从“正则直取”升级为“候选字段评分”。
- 支持两类候选：
1. `label_rule`：标签模糊匹配 + 邻近数字绑定。
2. `template_*`：模板识别后按数字栈顺序绑定（`fixed_gb12021_3`、`inverter_gb21455`）。
- 候选分数由以下因子组合：
`label_similarity / range_score / unit_score / layout_score / ocr_conf_score / template_score`。

## 算法路由（`backend/app/ac_algorithm.py`）

### 算法1（优先）
- 触发条件：存在 `cooling_season_kwh` 候选。
- 折算：
`power_w = (cooling_season_kwh / 1136) * 1000`
- 再按时长天数计算总电量与电费。

### 算法2（降级）
- 条件：无算法1时，优先 `max_input_power_w + rated_input_power_w`。
- 公式：
`E_day = (Pmax/1000)*t1 + (Prated*0.35/1000)*t2`
- `t1=min(1, hours_per_day)`，`t2=max(hours_per_day-1,0)`。
- 若缺失 `Pmax/Prated`，使用 `input_power_w` 兜底。

## 置信度分档
- `score >= 0.78`：`auto_applied`
- `0.55 <= score < 0.78`：`needs_confirmation`
- `< 0.55`：不采用

## 预处理与分支策略（`backend/app/preprocess.py`）
- 保留透视拉正函数 `perspective_rectify`。
- 新增 `choose_ocr_branch`：基于蓝框几何畸变分数选择 `original` 或 `rectified`，单请求只跑一次 OCR。
- 避免“有拉正图就盲选”导致的误裁剪回归。

## 可观测性（`backend/app/main.py`）
接口返回中新增/强化：
- `algorithm_path`
- `field_candidates`（含 `method`、`template_score`）
- `observability`：
  - `used_branch`
  - `rectify_meta`
  - `template_type / template_score`
  - `candidate_count`
  - `season_missing_reasons`
