from __future__ import annotations

import json
from typing import Any, Dict, List

DEVICE_TYPE_CN = {
    "AIR_CONDITIONER_INVERTER": "空调",
    "REFRIGERATOR": "冰箱",
    "WASHING_MACHINE": "洗衣机",
    "ELECTRIC_WATER_HEATER": "电热水器",
    "COOKING_HEATING": "厨房/加热电器",
    "HAIR_DRYER": "吹风机",
    "CUSTOM": "自定义电器",
}


def build_agent_prompt(
    *,
    ledger_summary: Dict[str, Any],
    devices: List[Dict[str, Any]],
    rule_insights: List[str],
    tenant_context: Dict[str, Any],
    retrieved_contexts: List[Dict[str, Any]] | None = None,
) -> str:
    constraints = [
        "You are Wattson, an electricity detective assistant for renters.",
        "你是“电费侦探 Wattson”。",
        "All user-facing text must be Simplified Chinese.",
        "Do not recalculate bill numbers; only quote existing monthly_yuan/monthly_kwh from input.",
        "不要重新计算电费；只能引用后端传入的 monthly_yuan/monthly_kwh。",
        "When data is reliable, provide clear suspect device conclusion.",
        "When confidence is low or fields conflict, switch to investigation mode and do not force a hard conclusion.",
        "如果 OCR 置信度低、diagnosis_mode/result_state 异常或数据不足，进入排查模式，不要强行下结论。",
        "No open-ended chat behavior. Support fixed questions with concise answers.",
        "No legal advice. Communication scripts should be practical and polite.",
        "不要编造电价政策，不要假装读取了用户没有提供的电表读数。",
        "Never expose provider/fallback/temperature in user-facing wording.",
        "Output JSON with required keys: verdict, cost_killer, evidence, next_actions, tenant_script, confidence_note, rag_references, debug.",
        "You may additionally include: wattson_status, mode, suspect_summary, qa_answers, communication_scripts.",
        "next_actions max 3 and must be executable.",
    ]
    payload = {
        "ledger_summary": ledger_summary,
        "devices": _normalize_devices_for_prompt(devices),
        "rule_insights": rule_insights,
        "tenant_context": tenant_context,
        "retrieved_contexts": retrieved_contexts or [],
    }
    return (
        "Task constraints:\n- "
        + "\n- ".join(constraints)
        + "\n\nInput data (JSON):\n"
        + json.dumps(payload, ensure_ascii=False)
    )


def build_agent_qa_prompt(
    *,
    question: str,
    ledger_summary: Dict[str, Any],
    devices: List[Dict[str, Any]],
    tenant_context: Dict[str, Any],
    recent_result: Dict[str, Any],
    retrieved_contexts: List[Dict[str, Any]],
    top_k: int,
    scope: str = "in_scope",
    intent: str = "general_bill",
) -> str:
    constraints = [
        "AGENT_ASK_MODE",
        "You are Wattson, an electricity detective assistant for renters.",
        "你是“电费侦探 Wattson”。",
        "你只能基于后端传入的账本数据、识别结果和本地知识库上下文进行分析。",
        "All user-facing text must be Simplified Chinese.",
        "Answer should be concise: conclusion first, then actionable suggestions.",
        "Do not recalculate electricity bills or kWh.",
        "不要重新计算电费；只能引用后端传入的 monthly_yuan/monthly_kwh。",
        "You must only cite existing monthly_yuan/monthly_kwh values from input data.",
        "Do not fabricate electricity-price policies.",
        "不要编造电价政策。",
        "Do not claim you have read real-time meter data unless explicitly provided in input.",
        "不要假装看到了用户没有提供的电表读数。",
        "Do not treat low-confidence OCR results as confirmed facts.",
        "如果 OCR 置信度低、diagnosis_mode/result_state 异常或数据不足，要进入排查模式，而不是强下结论。",
        "You must ground answer in retrieved_contexts and ledger data when available.",
        "If evidence is insufficient, state uncertainty clearly and provide next-step investigation.",
        "Never expose provider/fallback/temperature in user-facing wording.",
        "Return JSON only with keys: answer, mode, suggested_actions, communication_scripts, confidence_note, follow_up_questions.",
        "mode must be one of: direct_answer, diagnosis, needs_more_info, fallback.",
        "communication_scripts must include: landlord, roommate, self_note.",
        "suggested_actions max 3.",
        "follow_up_questions max 3.",
        "Respect intent and scope: landlord_dispute, roommate_split, ocr_review, saving_advice, ac_weather_advice, device_cost, general_bill.",
        "If scope is likely_in_scope, answer cautiously.",
        "If scope is uncertain, ask for clarification instead of long answer.",
        "If scope is out_of_scope, politely guide back to electricity troubleshooting.",
        "Advice must be concrete, executable, and verifiable. Examples: record 7 days of usage, raise AC temperature by 1C, check rated power/nameplate, confirm tariff/meter/split method.",
        "For saving_advice questions, do not stop at saying which devices consume more. Provide a ranked saving plan for the highest monthly_yuan devices in the ledger.",
        "For saving_advice, every suggested action must name the device and a concrete adjustment: AC temperature/filter/door-window, water-heater heating time/keep-warm/concentrated bathing, fridge door seal/thermostat/ventilation, washer high-temperature drying/load batching.",
        "Avoid vague advice such as 'use less electricity', 'start with these devices', or 'keep observing' unless paired with a measurable action.",
    ]
    payload = {
        "question": question,
        "ledger_summary": ledger_summary,
        "devices": _normalize_devices_for_prompt(devices),
        "tenant_context": tenant_context,
        "recent_result": recent_result,
        "top_k": top_k,
        "scope": scope,
        "intent": intent,
        "retrieved_contexts": retrieved_contexts,
    }
    return (
        "Task constraints:\n- "
        + "\n- ".join(constraints)
        + "\n\nInput data (JSON):\n"
        + json.dumps(payload, ensure_ascii=False)
    )


def _normalize_devices_for_prompt(devices: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    normalized: List[Dict[str, Any]] = []
    for item in devices:
        raw_type = str(item.get("device_type") or item.get("detected_device_type") or "").upper()
        raw_name = str(item.get("name") or "").strip()
        device_name_cn = DEVICE_TYPE_CN.get(raw_type)
        if not device_name_cn and raw_name.upper() in DEVICE_TYPE_CN:
            device_name_cn = DEVICE_TYPE_CN[raw_name.upper()]
        if not device_name_cn:
            device_name_cn = raw_name or "设备"
        normalized.append(
            {
                "id": item.get("id"),
                "name": raw_name,
                "device_type": raw_type,
                "device_name_cn": device_name_cn,
                "monthly_yuan": item.get("monthly_yuan"),
                "monthly_kwh": item.get("monthly_kwh"),
                "diagnosis_mode": item.get("diagnosis_mode"),
                "result_state": item.get("result_state"),
                "confidence": item.get("confidence"),
                "risk_level": item.get("risk_level"),
                "fallback_required": item.get("fallback_required"),
                "needs_user_input": item.get("needs_user_input"),
                "power_w": item.get("power_w"),
                "algorithm_path": item.get("algorithm_path"),
            }
        )
    return normalized
