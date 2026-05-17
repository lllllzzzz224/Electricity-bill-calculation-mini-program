from __future__ import annotations

import json
from typing import Any, Dict, List


def build_agent_prompt(
    *,
    ledger_summary: Dict[str, Any],
    devices: List[Dict[str, Any]],
    rule_insights: List[str],
    tenant_context: Dict[str, Any],
) -> str:
    constraints = [
        "Only use provided input data for diagnosis; never recalculate electricity bill numbers.",
        "Do not output formulas; do not modify monthly_yuan or monthly_kwh.",
        "If any device has low confidence, explicitly ask user to verify it.",
        "Do not fabricate product prices or market pricing claims.",
        "Output JSON only with keys: headline, summary, insights, actions, warnings, confidence_notes.",
    ]
    payload = {
        "ledger_summary": ledger_summary,
        "devices": devices,
        "rule_insights": rule_insights,
        "tenant_context": tenant_context,
    }
    return (
        "Task constraints:\n- "
        + "\n- ".join(constraints)
        + "\n\nInput data (JSON):\n"
        + json.dumps(payload, ensure_ascii=False)
    )
