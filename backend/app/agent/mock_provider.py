from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from .insight_schema import AgentMode
from .provider_base import AgentProvider, ProviderContext

DEVICE_TYPE_CN = {
    "AIR_CONDITIONER_INVERTER": "空调",
    "REFRIGERATOR": "冰箱",
    "WASHING_MACHINE": "洗衣机",
    "ELECTRIC_WATER_HEATER": "电热水器",
    "COOKING_HEATING": "厨房/加热电器",
    "HAIR_DRYER": "吹风机",
    "CUSTOM": "自定义电器",
}


class MockProvider(AgentProvider):
    name = "mock"

    def generate_json(self, prompt: str, ctx: ProviderContext) -> str:
        if "AGENT_ASK_MODE" in prompt:
            return _generate_ask_json(prompt)
        payload = _extract_payload(prompt)
        devices = payload.get("devices") if isinstance(payload.get("devices"), list) else []
        top = _pick_top_cost_device(devices)
        mode = _resolve_mode(devices, payload)

        if mode == "reliable" and top is not None:
            name = _display_name(top)
            monthly = _safe_float(top.get("monthly_yuan"))
            verdict = f"本月最可疑的是{name}，预计约 {_fmt_money(monthly)} 元/月，建议优先复核使用时长。"
            suspect_summary = f"{name}，约 {_fmt_money(monthly)} 元/月"
            next_actions = [
                {"priority": 1, "action": f"先复核{name}铭牌功率和型号", "why": "避免基础参数错误导致判断偏差。"},
                {"priority": 2, "action": "连续记录 7 天真实使用时长", "why": "确认高电费是否由使用习惯变化引起。"},
                {"priority": 3, "action": "下周对比账单变化再决定是否调整", "why": "用实际结果验证排查是否有效。"},
            ]
            reason = _cost_reason(str(top.get("device_type") or "").upper())
            confidence_note = "当前数据整体可用，结论可作为优先排查方向。"
        else:
            name = _display_name(top) if top else "该设备"
            verdict = "这次铭牌识别不够稳定，我先不直接判断哪台最耗电，建议先补拍铭牌或手动填写功率。"
            suspect_summary = "暂不下结论"
            next_actions = [
                {"priority": 1, "action": f"补拍{name}铭牌并确保文字清晰", "why": "提高识别稳定性后再判断更可靠。"},
                {"priority": 2, "action": "手动填写功率和每天使用时长", "why": "先补齐关键字段，避免空值或冲突。"},
                {"priority": 3, "action": "先记录 7 天用电习惯再复查", "why": "让判断建立在可复核的数据上。"},
            ]
            reason = "当前存在低置信度或字段冲突，不适合强行给出确定结论。"
            confidence_note = "建议复核铭牌后再看结论；当前先按排查路径推进。"

        top_monthly = _safe_float(top.get("monthly_yuan")) if top else None
        top_share = _safe_float(top.get("share_ratio")) if top else None
        top_name = _display_name(top) if top else None

        out = {
            "verdict": {"title": "电费侦探结论", "severity": _severity(top_monthly), "one_sentence": verdict},
            "cost_killer": {
                "device_id": top.get("id") if top else None,
                "device_name": top_name,
                "monthly_yuan": top_monthly,
                "share_ratio": top_share,
                "reason": reason,
            },
            "evidence": [
                {
                    "label": "可疑设备摘要",
                    "value": suspect_summary,
                    "reason": "基于账本已有 monthly_yuan 与 monthly_kwh 排序，不重新计算账单。",
                }
            ],
            "next_actions": next_actions,
            "tenant_script": f"我这边先按账本把{name}作为优先排查对象，先做一周使用记录，再和你一起核对电价和分摊方式。",
            "confidence_note": confidence_note,
            "rag_references": [],
            "debug": {"provider": self.name, "fallback_used": False, "temperature": ctx.temperature},
            "wattson_status": "我是 Wattson，正在根据你当前账本状态给出可执行排查建议。",
            "mode": mode,
            "suspect_summary": suspect_summary,
            "qa_answers": _qa_answers(mode, top_name or "该设备", top_monthly),
            "communication_scripts": {
                "landlord": "您好，我想确认本月电价单价、分摊方式，以及是否可以查看电表读数，便于核对账单。",
                "roommate": "我先做一周用电记录，不是指责任何人。我们一起看高耗电设备的使用时段，再决定怎么调整。",
                "self_check": "本周复核铭牌功率和型号，连续记录 7 天使用时长，下周对比账单变化。",
            },
        }
        return json.dumps(out, ensure_ascii=False)


def _generate_ask_json(prompt: str) -> str:
    payload = _extract_payload(prompt)
    question = str(payload.get("question") or "")
    devices = payload.get("devices") if isinstance(payload.get("devices"), list) else []
    top = _pick_top_cost_device(devices)
    contexts = payload.get("retrieved_contexts") if isinstance(payload.get("retrieved_contexts"), list) else []
    low_conf = any(((_safe_float(d.get("confidence")) or 1.0) < 0.7) for d in devices)
    low_conf = low_conf or any(str(d.get("risk_level") or "").lower() == "unknown" for d in devices)
    top_name = _display_name(top)
    top_yuan = _safe_float((top or {}).get("monthly_yuan"))

    suggested_actions = [
        "复核铭牌功率和型号",
        "连续记录 7 天使用时长",
        "和房东确认电价、分摊方式与电表读数",
    ]
    communication_scripts = {
        "landlord": "您好，我想确认本月电价单价、分摊方式，以及是否可以查看电表读数，便于核对账单。",
        "roommate": "我先做一周用电记录，不是指责任何人。我们一起看高耗电设备使用时段，再决定怎么调整。",
        "self_note": "先复核铭牌字段，记录 7 天使用时长，下周对比账单变化。",
    }
    follow_up_questions = ["哪个设备最可疑？", "这个识别结果靠谱吗？", "怎么继续排查？"]

    if "室友" in question or ("合租" in question and "分摊" in question):
        answer = "先结论：先约定分摊口径，再讨论谁用得多。建议用一周记录减少误会。"
        mode = "direct_answer"
        suggested_actions = ["记录共同设备使用时段", "约定分摊口径和时间范围", "沟通时避免指责语气"]
        communication_scripts = {
            "landlord": "",
            "roommate": "我想先用一周记录把用电情况看清楚，不是指责任何人。我们按同一个口径看共同设备和使用时段，再决定怎么分摊更公平。",
            "self_note": "记录分摊口径、共同设备、使用时段和参与人数。",
        }
        follow_up_questions = ["一周记录表怎么做？", "哪些设备要一起记？", "怎么避免吵架？"]
    elif "房东" in question or "电价" in question or "一度" in question or "分摊" in question:
        answer = "先结论：先把电价口径核对清楚，再判断是否异常。建议确认单价、分摊方式和电表读数。"
        mode = "direct_answer"
        suggested_actions = ["确认电价单价或租约约定", "核对总电表起止读数", "记录本月分摊方式"]
        communication_scripts = {
            "landlord": "您好，我想核对本月电费口径：电价单价是多少、起止电表读数是多少、分摊方式如何计算？",
            "roommate": "",
            "self_note": "保存账单截图、电表读数和房东说明，按时间整理。",
        }
        follow_up_questions = ["房东不给读数怎么办？", "分摊规则怎么问？", "还要留哪些证据？"]
    elif "热水器" in question:
        answer = "先结论：热水器贵通常和额定功率、加热时长、保温时间有关。先确认账本里的月费用，再核对 2000W 铭牌和真实开启时长。"
        mode = "direct_answer"
        suggested_actions = ["核对热水器额定功率和容量", "记录 7 天加热/保温时长", "集中洗浴并减少长时间保温"]
        communication_scripts = {
            "landlord": "",
            "roommate": "热水器可能受加热和保温时长影响比较大。我想先记录一周使用时段，再看是否需要集中洗浴或调整保温习惯。",
            "self_note": "记录每天加热时长、保温时段和洗浴人数，下周对比账本变化。",
        }
        follow_up_questions = ["热水器先看哪个参数？", "保温会不会很耗电？", "怎么记录更简单？"]
    elif "空调" in question:
        answer = f"先结论：空调如果每天长时间运行，账本里约 {_fmt_money(top_yuan)} 元/月的设备需要优先复核功率、时长和温度设置。"
        mode = "direct_answer"
        suggested_actions = ["核对空调功率和制冷季节耗电量字段", "连续记录 7 天真实使用时长", "温度上调 1℃ 后观察账单变化"]
        communication_scripts = {
            "landlord": "",
            "roommate": "我想先记录一周空调使用时长和温度设置，再看电费变化。这样先看数据，不直接归因到某个人。",
            "self_note": "记录每天开机时长、温度、模式和门窗状态，下周对比费用变化。",
        }
        follow_up_questions = ["空调先复核哪个字段？", "温度调高多少合适？", "7 天后怎么判断有效？"]
    elif "哪个设备" in question or "最可疑" in question:
        if low_conf:
            answer = "先结论：当前识别稳定性不足，我先不强行锁定单一设备。建议先复核铭牌。"
            mode = "needs_more_info"
        else:
            answer = f"先结论：当前最可疑的是{top_name}，账本约 {top_yuan:.2f} 元/月。建议先复核使用时长。"
            mode = "diagnosis"
    elif "识别" in question or "靠谱" in question or "准" in question:
        if low_conf:
            answer = "先结论：这次识别结果可靠性一般，建议补拍铭牌或手动填写功率。"
            mode = "needs_more_info"
        else:
            answer = "先结论：当前识别结果可用于排查，但建议做 7 天记录再验证。"
            mode = "diagnosis"
        suggested_actions = ["重新拍清晰铭牌", "手动填写功率/型号/使用时长", "暂不把本次结果当最终结论"]
        communication_scripts = {
            "landlord": "",
            "roommate": "",
            "self_note": "先补齐铭牌关键字段，再比较设备费用和使用时长。",
        }
        follow_up_questions = ["拍照时怎么避免反光？", "手动填哪些字段最关键？", "复核后先看哪项？"]
    elif "空调" in question or "省电" in question:
        answer = "先结论：空调省电优先控温和控时长。建议上调 1-2℃、减少长时间低温运行，并清洁滤网与检查门窗密封。"
        mode = "direct_answer"
        suggested_actions = ["优先调整最高费用设备的使用时段", "连续记录 7 天使用时长", "对比下周账单变化后再微调"]
        communication_scripts = {
            "landlord": "",
            "roommate": "",
            "self_note": "记录调整前后的时长和体感，再对比账单。",
        }
        follow_up_questions = ["先改哪个习惯最有效？", "7 天记录要怎么记？", "怎么判断调整有效？"]
    else:
        prefix = "当前知识库没有找到直接依据。" if not contexts else "先结论：可基于当前证据先做排查。"
        answer = f"{prefix} 建议先复核铭牌，记录 7 天使用时长，再看账单变化。"
        mode = "needs_more_info" if low_conf or not contexts else "direct_answer"

    out = {
        "answer": answer,
        "mode": mode,
        "suggested_actions": suggested_actions,
        "communication_scripts": communication_scripts,
        "confidence_note": "请将本回答作为排查建议，不作为计费结论。",
        "follow_up_questions": follow_up_questions,
    }
    return json.dumps(out, ensure_ascii=False)


def _extract_payload(prompt: str) -> Dict[str, Any]:
    marker = "Input data (JSON):"
    idx = prompt.rfind(marker)
    if idx < 0:
        return {}
    raw = prompt[idx + len(marker) :].strip()
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except Exception:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _safe_float(v: Any) -> Optional[float]:
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _pick_top_cost_device(devices: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    top = None
    best = -1.0
    for d in devices:
        monthly = _safe_float(d.get("monthly_yuan"))
        if monthly is None:
            continue
        if monthly > best:
            best = monthly
            top = d
    return top


def _display_name(d: Optional[Dict[str, Any]]) -> str:
    if not d:
        return "设备"
    raw_name = str(d.get("name") or "").strip()
    raw_type = str(d.get("device_type") or "").upper()
    if raw_name and raw_name.upper() in DEVICE_TYPE_CN:
        return DEVICE_TYPE_CN[raw_name.upper()]
    if raw_name:
        return raw_name
    return DEVICE_TYPE_CN.get(raw_type, "设备")


def _resolve_mode(devices: List[Dict[str, Any]], payload: Dict[str, Any]) -> AgentMode:
    if len(devices) < 1:
        return "investigate"
    if any(((_safe_float(d.get("confidence")) or 1.0) < 0.7) for d in devices):
        return "investigate"
    if any(str(d.get("risk_level") or "").lower() == "unknown" for d in devices):
        return "investigate"
    if any(bool(d.get("fallback_required")) or bool(d.get("needs_user_input")) for d in devices):
        return "investigate"
    if "rag_no_context_matched" in payload.get("rule_insights", []):
        return "investigate"
    return "reliable"


def _fmt_money(v: Optional[float]) -> str:
    return "-" if v is None else f"{v:.2f}"


def _severity(monthly: Optional[float]) -> str:
    if monthly is None:
        return "unknown"
    if monthly >= 200:
        return "high"
    if monthly >= 100:
        return "medium"
    return "low"


def _cost_reason(device_type: str) -> str:
    if "AIR_CONDITIONER" in device_type:
        return "空调通常连续运行时间长，且受温度与使用习惯影响大。"
    if "WATER_HEATER" in device_type:
        return "电热水器在高频洗浴或高温设定下，月电费提升明显。"
    if "REFRIGERATOR" in device_type:
        return "冰箱全天运行，若老化或频繁开关门会拉高耗电。"
    return "该设备在账本中月费用较高，建议优先排查使用时长和参数准确性。"


def _qa_answers(mode: AgentMode, name: str, monthly_yuan: Optional[float]) -> Dict[str, str]:
    money = _fmt_money(monthly_yuan)
    if mode == "reliable":
        return {
            "why_high_bill": f"这个月电费偏高的主要原因是 {name} 在账本中的月费用较高（约 {money} 元/月）。",
            "which_suspect": f"当前最可疑设备是 {name}。",
            "is_reliable": "当前识别与账本字段整体可用，结论可作为优先排查方向。",
            "landlord_rate": "可直接确认三点：电价单价、分摊方式、是否可查看电表读数。",
            "ac_saving": "空调建议先调高 1-2℃、减少长时间低温连续运行，并清洁滤网。",
        }
    return {
        "why_high_bill": "目前更可能是识别不稳定或字段不完整，先排查后再下结论更稳妥。",
        "which_suspect": "当前暂不下结论，建议先补拍铭牌或手动填写功率再判断。",
        "is_reliable": "这次结果可靠性一般，建议优先复核铭牌功率和型号。",
        "landlord_rate": "先和房东确认电价单价、分摊方式、以及电表读数口径。",
        "ac_saving": "先做 7 天使用记录，再针对空调温度和时长做小幅调整，观察账单变化。",
    }
