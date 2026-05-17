from __future__ import annotations

import json

from .provider_base import AgentProvider, ProviderContext


class MockProvider(AgentProvider):
    name = "mock"

    def generate_json(self, prompt: str, ctx: ProviderContext) -> str:
        payload = {
            "headline": "Ledger diagnosis is ready",
            "summary": "Generated from ledger and rule insights. No bill recalculation was performed.",
            "insights": [
                "Prioritize high-risk devices first.",
                "Review low-confidence OCR devices before making decisions.",
            ],
            "actions": [
                "Reduce top-cost device runtime by 10%-20% and observe one billing cycle.",
                "Complete missing fields for unknown-risk devices.",
            ],
            "warnings": [f"provider={self.name}", f"temperature={ctx.temperature}"],
            "confidence_notes": ["Advisory output only; billing logic remains on backend rule engine."],
        }
        return json.dumps(payload, ensure_ascii=False)
