from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Literal, Optional

from ..rag.knowledge_base import MarkdownKnowledgeBase
from ..rag.retriever import KeywordRetriever
from .deepseek_provider import DeepseekProvider
from .mock_provider import DEVICE_TYPE_CN, MockProvider
from .prompt_builder import build_agent_qa_prompt
from .provider_base import AgentProvider, ProviderCallError, ProviderConfigError, ProviderContext
from .qa_schema import AgentAskCommunicationScripts, AgentAskContext, AgentAskRequest, AgentAskResponse

DEFAULT_PROVIDER = "mock"
DEFAULT_TEMPERATURE = 0.3
ALLOWED_MODES = {"direct_answer", "diagnosis", "needs_more_info", "fallback"}

Scope = Literal["in_scope", "likely_in_scope", "uncertain", "out_of_scope"]
Intent = Literal[
    "landlord_dispute",
    "roommate_split",
    "ocr_review",
    "saving_advice",
    "ac_weather_advice",
    "device_cost",
    "general_bill",
]

STRONG_RELATED = {
    "电费",
    "电价",
    "电表",
    "用电",
    "耗电",
    "功率",
    "度电",
    "一度",
    "账单",
    "房东",
    "租房",
    "合租",
    "分摊",
    "室友",
    "空调",
    "热水器",
    "冰箱",
    "洗衣机",
    "吹风机",
    "电器",
    "铭牌",
    "ocr",
    "识别",
    "拍照",
    "省电",
    "节能",
}
WEAK_RELATED = {"太贵", "被坑", "异常", "不合理", "怎么算", "多少钱", "一晚上", "一个月", "水电"}
WEATHER_WORDS = {"天气", "气温", "多少度", "高温", "下雨", "潮湿", "闷热", "降温", "冷", "热", "湿度"}
WEATHER_ELECTRIC_WORDS = {"空调", "制冷", "制热", "除湿", "温度", "省电", "电费", "耗电"}
OUT_OF_SCOPE_WORDS = {"股票", "小说", "论文", "游戏", "电影", "减肥", "恋爱", "旅游", "买车", "炒币"}


@dataclass(frozen=True)
class AskIntentState:
    scope: Scope
    intent: Intent
    low_confidence: bool
    top_device_name: str
    top_device_monthly_yuan: Optional[float]


CONTEXT_PRESENTATION = (
    (
        "tenant-electricity-disputes",
        "常见租房电费争议处理",
        "用于核对电价、分摊口径和电表读数。",
    ),
    (
        "inverter-ac-saving-tips",
        "空调用电排查建议",
        "用于空调温度、时长和模式的节能排查。",
    ),
    (
        "water-heater-saving-tips",
        "热水器用电排查建议",
        "用于热水器功率、时长和用水习惯排查。",
    ),
    (
        "ocr-confidence",
        "OCR 低置信度复核建议",
        "用于补拍铭牌和手动补充参数的复核路径。",
    ),
)


class AgentAskService:
    def __init__(self) -> None:
        self.provider_name = _resolve_provider_name()
        self.temperature = _resolve_temperature(os.getenv("LLM_TEMPERATURE"))
        self._provider_error: Optional[str] = None
        try:
            self._provider = self._build_provider(self.provider_name)
        except ProviderConfigError as exc:
            self._provider = MockProvider()
            self._provider_error = str(exc)
        self._provider_ctx = ProviderContext(model=self._resolve_model(), temperature=self.temperature)
        self._kb = MarkdownKnowledgeBase()
        self._retriever = KeywordRetriever()

    def ask(self, req: AgentAskRequest) -> AgentAskResponse:
        state = _resolve_state(req)
        used_contexts = self._resolve_contexts(req, state)
        present_contexts = _present_contexts(used_contexts)

        if state.scope == "out_of_scope":
            return self._out_of_scope_response(req, state)
        if state.scope == "uncertain":
            return self._uncertain_response(req, state)

        if self._provider_error:
            return self._fallback(
                req,
                used_contexts,
                state=state,
                mode="fallback",
                reason=f"provider config error: {self._provider_error}",
            )

        prompt = build_agent_qa_prompt(
            question=req.question,
            ledger_summary=req.ledger_summary or {},
            devices=req.devices,
            tenant_context=req.tenant_context or {},
            recent_result=req.recent_result or {},
            retrieved_contexts=[x.model_dump() for x in used_contexts],
            top_k=req.top_k,
            scope=state.scope,
            intent=state.intent,
        )

        try:
            raw = self._provider.generate_json(prompt, self._provider_ctx)
            parsed = json.loads(raw)
            bundle = _rule_bundle(req, state, used_contexts)
            provider_payload = _validate_provider_payload(parsed)
            if state.intent == "saving_advice" and _saving_output_is_weak(provider_payload, req):
                provider_payload = _saving_plan_payload(req, state)

            mode = str(provider_payload.get("mode", "fallback"))
            if state.low_confidence and mode in {"direct_answer", "diagnosis"}:
                mode = "needs_more_info"
            if state.scope == "likely_in_scope" and mode == "direct_answer":
                mode = "diagnosis"

            response = AgentAskResponse.model_validate(
                {
                    "success": True,
                    "answer": provider_payload["answer"],
                    "mode": mode,
                    "suggested_actions": _take3(provider_payload["suggested_actions"] or bundle["suggested_actions"]),
                    "communication_scripts": _merge_scripts(provider_payload["communication_scripts"], bundle["communication_scripts"]),
                    "used_contexts": [x.model_dump() for x in present_contexts],
                    "confidence_note": _merge_confidence_note(provider_payload["confidence_note"], bundle["confidence_note"]),
                    "follow_up_questions": _take3(provider_payload["follow_up_questions"] or bundle["follow_up_questions"]),
                    "debug": {
                        "provider": self.provider_name,
                        "fallback_used": False,
                        "temperature": round(self.temperature, 3),
                    },
                }
            )
            if _contains_recalc_behavior(response):
                return self._fallback(
                    req,
                    used_contexts,
                    state=state,
                    mode="fallback",
                    reason="LLM output violates no-recalculation rule",
                )
            return response
        except (ProviderCallError, ProviderConfigError, ValueError, TypeError, json.JSONDecodeError) as exc:
            return self._fallback(req, used_contexts, state=state, mode="fallback", reason=f"provider call failed: {exc}")

    def _resolve_contexts(self, req: AgentAskRequest, state: AskIntentState) -> List[AgentAskContext]:
        chunks = self._kb.load_chunks()
        top = _highest_cost_device(req.devices)
        device_type = str((top or {}).get("device_type") or "CUSTOM")
        monthly_yuan = float((top or {}).get("monthly_yuan") or 0.0)
        risk_level = str((top or {}).get("risk_level") or "unknown")
        retrieved = self._retriever.retrieve(
            chunks=chunks,
            device_type=device_type,
            risk_level=risk_level,
            monthly_yuan=monthly_yuan,
            question=req.question,
            tenant_context=json.dumps(req.tenant_context or {}, ensure_ascii=False),
            top_k=req.top_k,
        )
        contexts = [AgentAskContext(source=x.source, title=x.title, content=x.content, score=x.score) for x in retrieved]
        return _filter_contexts_by_intent(contexts, state.intent, req.top_k)

    def _out_of_scope_response(self, req: AgentAskRequest, state: AskIntentState) -> AgentAskResponse:
        return AgentAskResponse(
            success=True,
            mode="fallback",
            answer="这个问题不在 Wattson 的电费排查范围内。我可以帮你排查电费、设备耗电、识别复核和分摊沟通。",
            suggested_actions=[
                "你可以问：这个月电费为什么高？",
                "你可以问：哪个设备最可疑？",
                "你可以问：怎么和房东确认电价？",
            ],
            communication_scripts=AgentAskCommunicationScripts(landlord="", roommate="", self_note="先聚焦电费相关问题再继续排查。"),
            used_contexts=[],
            confidence_note="当前问题不属于电费排查范围，已返回引导建议。",
            follow_up_questions=["这个月电费为什么高？", "哪个设备最可疑？", "怎么和房东确认电价？"],
            debug={"provider": "rule", "fallback_used": True, "temperature": None},
        )

    def _uncertain_response(self, req: AgentAskRequest, state: AskIntentState) -> AgentAskResponse:
        return AgentAskResponse(
            success=True,
            mode="needs_more_info",
            answer="我先不直接下结论。你希望我优先帮你排查哪一类：电费异常、设备耗电、房东分摊，还是识别复核？",
            suggested_actions=[
                "回复：电费异常排查",
                "回复：设备耗电排查",
                "回复：房东/室友分摊沟通",
            ],
            communication_scripts=AgentAskCommunicationScripts(landlord="", roommate="", self_note="先明确排查方向，再给具体建议。"),
            used_contexts=[],
            confidence_note="当前问题意图不够明确，建议先选择排查方向。",
            follow_up_questions=["电费异常怎么排查？", "哪个设备最可疑？", "这个识别结果靠谱吗？"],
            debug={"provider": "rule", "fallback_used": True, "temperature": None},
        )

    def _fallback(
        self,
        req: AgentAskRequest,
        contexts: List[AgentAskContext],
        *,
        state: AskIntentState,
        mode: str,
        reason: str,
    ) -> AgentAskResponse:
        bundle = _rule_bundle(req, state, contexts)
        present_contexts = _present_contexts(contexts)
        final_mode: str = mode
        if state.low_confidence and final_mode in {"direct_answer", "diagnosis"}:
            final_mode = "needs_more_info"
        return AgentAskResponse(
            success=True,
            answer=bundle["answer"],
            mode=final_mode,  # type: ignore[arg-type]
            suggested_actions=bundle["suggested_actions"],
            communication_scripts=AgentAskCommunicationScripts(**bundle["communication_scripts"]),
            used_contexts=present_contexts,
            confidence_note=_append_note(bundle["confidence_note"], f"当前由规则兜底生成（{reason}）。"),
            follow_up_questions=bundle["follow_up_questions"],
            debug={"provider": "fallback", "fallback_used": True, "temperature": None},
        )

    def _build_provider(self, name: str) -> AgentProvider:
        if name == "mock":
            return MockProvider()
        if name == "xiaomi":
            from .xiaomi_provider import XiaomiProvider

            return XiaomiProvider(
                api_key=os.getenv("XIAOMI_API_KEY", ""),
                base_url=os.getenv("XIAOMI_BASE_URL", ""),
                model=os.getenv("XIAOMI_MODEL", ""),
            )
        if name == "deepseek":
            return DeepseekProvider(
                api_key=os.getenv("DEEPSEEK_API_KEY", ""),
                base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
                model=os.getenv("DEEPSEEK_MODEL", "deepseek-chat"),
            )
        return MockProvider()

    def _resolve_model(self) -> str:
        if self.provider_name == "xiaomi":
            return os.getenv("XIAOMI_MODEL", "")
        if self.provider_name == "deepseek":
            return os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
        return "mock-local"


def _resolve_provider_name() -> str:
    raw = os.getenv("AGENT_PROVIDER")
    if raw is None or not raw.strip():
        raw = os.getenv("LLM_PROVIDER", DEFAULT_PROVIDER)
    return raw.strip().lower() or DEFAULT_PROVIDER


def _resolve_temperature(raw: Optional[str]) -> float:
    if raw is None or not raw.strip():
        return DEFAULT_TEMPERATURE
    try:
        value = float(raw)
    except ValueError:
        return DEFAULT_TEMPERATURE
    return max(0.0, min(1.0, value))


def _resolve_state(req: AgentAskRequest) -> AskIntentState:
    question = (req.question or "").strip()
    ql = question.lower()
    low_conf = _has_low_confidence(req.devices)
    top = _highest_cost_device(req.devices)
    top_name = _display_name(top)
    top_yuan = _safe_float((top or {}).get("monthly_yuan"))

    strong_hits = sum(1 for token in STRONG_RELATED if token in ql or token in question)
    weak_hits = sum(1 for token in WEAK_RELATED if token in ql or token in question)
    out_hits = sum(1 for token in OUT_OF_SCOPE_WORDS if token in ql or token in question)
    weather_hits = sum(1 for token in WEATHER_WORDS if token in ql or token in question)
    weather_power_hits = sum(1 for token in WEATHER_ELECTRIC_WORDS if token in ql or token in question)

    if strong_hits > 0:
        scope: Scope = "in_scope"
    elif weather_hits > 0 and weather_power_hits > 0:
        scope = "likely_in_scope"
    elif weak_hits > 0:
        scope = "likely_in_scope"
    elif out_hits > 0:
        scope = "out_of_scope"
    else:
        scope = "uncertain"

    if out_hits > 0 and strong_hits == 0 and weather_power_hits == 0:
        scope = "out_of_scope"

    intent = _resolve_intent(question, ql)
    return AskIntentState(
        scope=scope,
        intent=intent,
        low_confidence=low_conf,
        top_device_name=top_name,
        top_device_monthly_yuan=top_yuan,
    )


def _resolve_intent(question: str, ql: str) -> Intent:
    if any(x in question for x in ["室友", "一起住"]) or ("合租" in question and "分摊" in question):
        return "roommate_split"
    if any(x in question for x in ["房东", "电价", "一度", "乱收", "公摊", "电表"]) or "分摊" in question:
        return "landlord_dispute"
    if any(x in ql for x in ["ocr"]) or any(x in question for x in ["识别", "看不清", "拍不清", "铭牌", "准不准", "识别错"]):
        return "ocr_review"
    if any(x in question for x in ["天气", "气温", "多少度", "高温", "潮湿", "闷热", "湿度"]) and any(
        x in question for x in ["空调", "温度", "除湿", "省电"]
    ):
        return "ac_weather_advice"
    if any(x in question for x in ["省电", "降低", "节省", "怎么省", "少花"]):
        return "saving_advice"
    if any(x in question for x in ["空调", "热水器", "冰箱", "洗衣机", "耗电", "为什么贵", "哪个最贵"]):
        return "device_cost"
    return "general_bill"


def _filter_contexts_by_intent(contexts: List[AgentAskContext], intent: Intent, top_k: int) -> List[AgentAskContext]:
    if not contexts:
        return []
    if intent in {"landlord_dispute", "roommate_split"}:
        preferred = [x for x in contexts if "tenant-electricity-disputes" in x.source]
        others = [x for x in contexts if x not in preferred]
        return (preferred + others)[:top_k]
    if intent in {"saving_advice", "ac_weather_advice"}:
        preferred = [x for x in contexts if "inverter-ac-saving-tips" in x.source]
        others = [x for x in contexts if x not in preferred]
        return (preferred + others)[:top_k]
    return contexts[:top_k]


def _rule_bundle(req: AgentAskRequest, state: AskIntentState, contexts: List[AgentAskContext]) -> Dict[str, Any]:
    low = state.low_confidence
    name = state.top_device_name
    amount = state.top_device_monthly_yuan
    question = (req.question or "").strip()
    no_context = len(contexts) == 0
    amount_text = f"{amount:.2f}" if amount is not None else "-"

    if state.intent == "landlord_dispute":
        answer = "先结论：先确认账单口径，再判断是否被多收。重点核对电价单价、电表起止读数和分摊规则。"
        actions = ["确认电价单价", "核对电表起止读数", "确认公摊/损耗/分摊方式"]
        scripts = {
            "landlord": "您好，我想核对本月电费口径：电价单价是多少、起止电表读数是多少、分摊规则如何计算？",
            "roommate": "",
            "self_note": "保留账单截图、电表读数、房东口径说明，按时间整理证据。",
        }
        note = "建议基于账单证据沟通，避免只凭体感判断。"
        followups = ["如果房东不给电表读数怎么办？", "分摊规则怎么说更清楚？", "还要核对哪些证据？"]
    elif state.intent == "roommate_split":
        answer = "先结论：先统一分摊口径，再讨论谁用得多。建议先做一周记录，避免指责式沟通。"
        actions = ["记录共同设备使用时段", "约定分摊口径与时间范围", "沟通时避免指责语气"]
        scripts = {
            "landlord": "",
            "roommate": "我想先用一周记录把数据看清楚，不是要指责任何人。我们按同一口径算分摊，再决定怎么调整更公平。",
            "self_note": "记录分摊口径、时间区间、共同设备使用证据。",
        }
        note = "先对齐口径，再对齐结论。"
        followups = ["怎么设计一周记录表？", "哪些设备要一起记？", "怎么避免吵架？"]
    elif state.intent == "ocr_review":
        answer = "先结论：当前不适合直接下确定结论，先把识别质量修正后再判断最稳妥。"
        actions = ["重新拍清晰铭牌（正对、光线充足）", "手动填写功率或型号", "复核识别字段后再看结论"]
        scripts = {
            "landlord": "",
            "roommate": "",
            "self_note": "先补齐铭牌字段，再做设备比较。",
        }
        note = "当前不适合直接下确定结论，建议先复核铭牌。"
        followups = ["拍照时怎么避免反光？", "手动填哪些字段最关键？", "复核后先看哪个指标？"]
    elif state.intent == "saving_advice":
        return _saving_plan_payload(req, state)
    elif state.intent == "ac_weather_advice":
        answer = "先结论：如果今天气温较高或湿度较高，先控温再控湿更省电。"
        actions = ["制冷先设 26-27℃", "湿度高时短时除湿后切回制冷", "配合风扇并关门窗减少无效制冷"]
        scripts = {"landlord": "", "roommate": "", "self_note": "记录温度设置与时长，再对比次日电费趋势。"}
        note = "当前未读取实时天气，仅按你描述和通用场景给出建议。"
        followups = ["除湿开多久合适？", "晚上温度要不要再调？", "风扇和空调怎么搭配？"]
    elif state.intent == "device_cost":
        if not req.devices:
            answer = "先结论：账本设备不足，暂时无法定位最可疑设备。建议先补充设备后再比较。"
            actions = ["先补充主要高耗电设备", "填写功率和使用时长", "再按月费用排序排查"]
            scripts = {"landlord": "", "roommate": "", "self_note": "先补账本，再做设备排序。"}
            note = "设备数据不足，当前仅能给通用排查路径。"
            followups = ["先补哪几台设备？", "功率填多少合适？", "排序后怎么排查？"]
        elif low:
            answer = "先结论：当前识别稳定性不足，我先不强行下最可疑设备结论。建议先复核铭牌。"
            actions = ["复核最高费用设备铭牌字段", "记录 7 天使用时长", "复核后再比较设备费用"]
            scripts = {"landlord": "", "roommate": "", "self_note": "先修正字段，再比较设备费用。"}
            note = "识别稳定性不足，建议先复核铭牌。"
            followups = ["先复核哪台设备？", "7 天记录怎么记？", "复核后看哪项变化？"]
        else:
            answer = f"先结论：当前最可疑设备是{name}，账本约 {amount_text} 元/月。建议优先核对它的功率和时长。"
            actions = ["先锁定最高月费用设备", "核对功率与使用时长", "连续观察 7 天费用变化"]
            scripts = {"landlord": "", "roommate": "", "self_note": "优先复核最高费用设备，再做二次排序。"}
            note = "结论基于账本已有月费用排序，不重新计算账单。"
            followups = ["这台设备为什么可能贵？", "先改时长还是功率？", "7 天后怎么复盘？"]
    else:
        answer = "先结论：先从账本最高费用设备和电价口径同时排查，通常能最快定位问题。"
        actions = ["先看账本最高费用设备", "核对电价和分摊方式", "补充高耗电设备并记录 7 天变化"]
        scripts = {
            "landlord": "您好，我想先核对电价单价和分摊方式，方便确认本月账单是否一致。",
            "roommate": "",
            "self_note": "先对齐口径，再比较设备与使用时长。",
        }
        note = "当前建议基于账本和规则生成。"
        followups = ["先核对哪一项最关键？", "如何判断是否异常？", "下一步先找谁沟通？"]

    if no_context and state.scope in {"in_scope", "likely_in_scope"} and state.intent not in {"ocr_review", "ac_weather_advice"}:
        note = _append_note(note, "当前知识库没有找到直接依据，已给通用排查建议。")
    if low and state.intent not in {"ocr_review"}:
        note = _append_note(note, "识别稳定性偏低，建议优先复核铭牌。")
    if "天气" in question and state.intent == "ac_weather_advice":
        note = _append_note(note, "未接入实时天气 API。")

    return {
        "answer": answer,
        "suggested_actions": _take3(actions),
        "communication_scripts": scripts,
        "confidence_note": note,
        "follow_up_questions": _take3(followups),
    }


def _take3(items: List[str]) -> List[str]:
    out: List[str] = []
    for x in items:
        v = str(x or "").strip()
        if v and v not in out:
            out.append(v)
        if len(out) >= 3:
            break
    return out


def _merge_confidence_note(provider_note: str, rule_note: str) -> str:
    p = (provider_note or "").strip()
    r = (rule_note or "").strip()
    if not p:
        return r
    if not r:
        return p
    if r in p:
        return p
    return f"{p} {r}"


def _saving_output_is_weak(payload: Dict[str, Any], req: AgentAskRequest) -> bool:
    text = " ".join(
        [
            str(payload.get("answer") or ""),
            *[str(x or "") for x in payload.get("suggested_actions", [])],
            str(payload.get("confidence_note") or ""),
        ]
    )
    concrete_terms = [
        "26",
        "27",
        "温度",
        "保温",
        "集中洗浴",
        "门封",
        "滤网",
        "散热",
        "高温烘干",
        "7 天",
        "7天",
        "时长",
        "铭牌",
    ]
    device_terms = ["空调", "热水器", "冰箱", "洗衣机", "吹风机"]
    if not any(term in text for term in concrete_terms):
        return True
    if not any(term in text for term in device_terms):
        return True
    top = _highest_cost_device(req.devices)
    if top is not None:
        top_name = _display_name(top)
        if top_name not in text:
            return True
    generic_terms = ["建议优先从", "持续观察", "耗电大户", "入手节电"]
    return sum(1 for term in generic_terms if term in text) >= 2 and len(payload.get("suggested_actions", [])) < 3


def _saving_plan_payload(req: AgentAskRequest, state: AskIntentState) -> Dict[str, Any]:
    ranked = _rank_devices(req.devices)
    if not ranked:
        return {
            "mode": "needs_more_info",
            "answer": "先结论：现在账本里缺少可用设备数据，我不能判断先省哪一块。先补充高耗电设备，再做省电方案。",
            "suggested_actions": ["先补充空调/热水器/冰箱等常用设备", "填写功率和每天使用时长", "记录 7 天后再比较账本变化"],
            "communication_scripts": {"landlord": "", "roommate": "", "self_note": "先补齐账本设备、功率、使用时长，再生成省电计划。"},
            "confidence_note": "设备数据不足，当前只能给补充数据路径。",
            "follow_up_questions": ["先补哪几台设备？", "功率在哪里看？", "7 天记录怎么做？"],
        }

    top_lines = []
    actions: List[str] = []
    for device in ranked[:3]:
        name = _display_name(device)
        monthly = _safe_float(device.get("monthly_yuan"))
        money = f"{monthly:.2f} 元/月" if monthly is not None else "费用未知"
        top_lines.append(f"{name}（{money}）")
        actions.append(_device_saving_action(device))

    answer = (
        f"先结论：先别平均省电，先盯账本里最贵的 {('、'.join(top_lines[:2]))}。"
        f"本周直接做 3 件事：{actions[0]}；"
    )
    if len(actions) > 1:
        answer += f"{actions[1]}；"
    answer += "连续记录 7 天，比较调整前后的账本变化。"

    scripts = {
        "landlord": "",
        "roommate": _saving_roommate_script(ranked),
        "self_note": "记录每天设备使用时长、模式/温度/保温状态和体感；7 天后对比账本月费用最高设备是否下降。",
    }
    confidence_note = "这是基于当前账本费用排序给出的省电排查策略，不重新计算电费。"
    if state.low_confidence:
        confidence_note += " 有设备识别稳定性一般，铭牌可以复核，但省电动作可以先从使用习惯开始试。"

    return {
        "mode": "direct_answer",
        "answer": answer,
        "suggested_actions": _take3([*actions, "连续记录 7 天并对比账本变化"]),
        "communication_scripts": scripts,
        "confidence_note": confidence_note,
        "follow_up_questions": ["先改哪台最划算？", "7 天记录表怎么做？", "怎么判断真的省下来了？"],
    }


def _rank_devices(devices: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return sorted(devices or [], key=lambda item: _safe_float(item.get("monthly_yuan")) or -1.0, reverse=True)


def _device_saving_action(device: Dict[str, Any]) -> str:
    name = _display_name(device)
    dtype = str(device.get("device_type") or device.get("name") or "").upper()
    if "WATER_HEATER" in dtype or "热水器" in name:
        return f"{name}：核对额定功率，减少长时间保温，尽量集中洗浴并记录实际加热时长"
    if "AIR_CONDITIONER" in dtype or "空调" in name:
        return f"{name}：制冷先设 26-27℃，温度上调 1℃ 试 7 天，清洁滤网并关好门窗"
    if "REFRIGERATOR" in dtype or "冰箱" in name:
        return f"{name}：检查门封、温控档位和背部散热空间，减少频繁开门"
    if "WASHING_MACHINE" in dtype or "洗衣机" in name:
        return f"{name}：集中洗涤，少用高温烘干，优先选择节能/冷水模式"
    if "HAIR_DRYER" in dtype or "吹风机" in name:
        return f"{name}：缩短单次使用时长，先擦干头发再吹，避免高档长时间连续使用"
    return f"{name}：核对功率和使用时长，先减少高峰长时间连续使用"


def _saving_roommate_script(devices: List[Dict[str, Any]]) -> str:
    names = "、".join(_display_name(x) for x in devices[:2]) or "高耗电设备"
    return f"我想先针对账本里费用最高的 {names} 做一周记录，不是指责任何人。我们先试着调整使用习惯，再看下周电费有没有变化。"


def _validate_provider_payload(parsed: Any) -> Dict[str, Any]:
    if not isinstance(parsed, dict):
        raise ValueError("provider output must be an object")
    answer = str(parsed.get("answer") or "").strip()
    mode = str(parsed.get("mode") or "").strip()
    suggested_actions = parsed.get("suggested_actions")
    communication_scripts = parsed.get("communication_scripts")
    confidence_note = str(parsed.get("confidence_note") or "").strip()
    follow_up_questions = parsed.get("follow_up_questions")
    if not answer:
        raise ValueError("provider answer missing")
    if mode not in ALLOWED_MODES:
        raise ValueError("provider mode invalid")
    if not isinstance(suggested_actions, list) or not any(str(x or "").strip() for x in suggested_actions):
        raise ValueError("provider suggested_actions missing")
    if not isinstance(communication_scripts, dict):
        raise ValueError("provider communication_scripts missing")
    for key in ("landlord", "roommate", "self_note"):
        if key not in communication_scripts:
            raise ValueError(f"provider communication_scripts.{key} missing")
    if not confidence_note:
        raise ValueError("provider confidence_note missing")
    if not isinstance(follow_up_questions, list):
        raise ValueError("provider follow_up_questions missing")
    return {
        "answer": answer,
        "mode": mode,
        "suggested_actions": [str(x or "").strip() for x in suggested_actions if str(x or "").strip()],
        "communication_scripts": {
            "landlord": str(communication_scripts.get("landlord") or "").strip(),
            "roommate": str(communication_scripts.get("roommate") or "").strip(),
            "self_note": str(communication_scripts.get("self_note") or "").strip(),
        },
        "confidence_note": confidence_note,
        "follow_up_questions": [str(x or "").strip() for x in follow_up_questions if str(x or "").strip()],
    }


def _merge_scripts(provider_scripts: Dict[str, str], fallback_scripts: Dict[str, str]) -> Dict[str, str]:
    return {
        "landlord": provider_scripts.get("landlord") or fallback_scripts.get("landlord", ""),
        "roommate": provider_scripts.get("roommate") or fallback_scripts.get("roommate", ""),
        "self_note": provider_scripts.get("self_note") or fallback_scripts.get("self_note", ""),
    }


def _highest_cost_device(devices: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    best = None
    best_cost = -1.0
    for device in devices:
        cost = _safe_float(device.get("monthly_yuan")) or 0.0
        if cost > best_cost:
            best = device
            best_cost = cost
    return best


def _safe_float(v: Any) -> Optional[float]:
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _display_name(device: Optional[Dict[str, Any]]) -> str:
    if not device:
        return "设备"
    raw_name = str(device.get("name") or "").strip()
    raw_type = str(device.get("device_type") or "").upper()
    if raw_name and raw_name.upper() in DEVICE_TYPE_CN:
        return DEVICE_TYPE_CN[raw_name.upper()]
    if raw_name:
        return raw_name
    return DEVICE_TYPE_CN.get(raw_type, "设备")


def _has_low_confidence(devices: List[Dict[str, Any]]) -> bool:
    if not devices:
        return True
    for device in devices:
        confidence = _safe_float(device.get("confidence"))
        diagnosis_mode = str(device.get("diagnosis_mode") or "").lower()
        if confidence is not None and confidence < 0.7:
            return True
        if str(device.get("risk_level") or "").lower() == "unknown":
            return True
        if bool(device.get("fallback_required")) or bool(device.get("needs_user_input")):
            return True
        if diagnosis_mode in {"needs_review", "needs_user_input", "fallback"}:
            return True
    return False


def _append_note(current: str, addition: str) -> str:
    c = (current or "").strip()
    a = (addition or "").strip()
    if not a:
        return c
    if not c:
        return a
    if a in c:
        return c
    return f"{c} {a}"


def _contains_recalc_behavior(output: AgentAskResponse) -> bool:
    text = " ".join([output.answer, *output.suggested_actions, output.confidence_note]).lower()
    banned = ("recalculate monthly", "recalculate electricity", "monthly_yuan=", "monthly_kwh=", "set monthly_kwh")
    return any(token in text for token in banned)


def _present_contexts(contexts: List[AgentAskContext]) -> List[AgentAskContext]:
    output: List[AgentAskContext] = []
    for ctx in contexts:
        source = str(ctx.source or "")
        title = str(ctx.title or "").strip()
        source_label = "通用电费排查建议"
        title_label = title if title and ".md" not in title else "电费排查参考"
        content_label = "用于提供当前问题的排查依据。"

        src_lower = source.lower()
        for token, mapped_title, mapped_purpose in CONTEXT_PRESENTATION:
            if token in src_lower:
                source_label = mapped_title
                title_label = mapped_title
                content_label = mapped_purpose
                break

        output.append(
            AgentAskContext(
                source=source_label,
                title=title_label,
                content=content_label,
                score=ctx.score,
            )
        )
    return output
