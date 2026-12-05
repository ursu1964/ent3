"""Known action vocabulary and risk classification."""

from enum import StrEnum


class RiskLevel(StrEnum):
    L0 = "L0"
    L1 = "L1"
    L2 = "L2"
    L3 = "L3"
    L4 = "L4"


class Action(StrEnum):
    DOCUMENT_READ = "document.read"
    DOCUMENT_SUMMARIZE = "document.summarize"
    DOCUMENT_EXTRACT = "document.extract"
    SOURCE_READ = "source.read"
    INFERENCE_INVOKE = "inference.invoke"
    TOOL_EXECUTE = "tool.execute"
    STATE_CHANGE = "state.change"
    CONFIGURATION_CHANGE = "configuration.change"
    SECURITY_CHANGE = "security.change"
    INFRASTRUCTURE_CHANGE = "infrastructure.change"
    FINANCIAL_ACTION = "financial.action"
    EXTERNAL_PROVIDER_CALL = "provider.external.call"
    PROHIBITED = "prohibited"


ACTION_RISK: dict[Action, RiskLevel] = {
    Action.DOCUMENT_READ: RiskLevel.L0,
    Action.DOCUMENT_SUMMARIZE: RiskLevel.L0,
    Action.DOCUMENT_EXTRACT: RiskLevel.L0,
    Action.SOURCE_READ: RiskLevel.L0,
    Action.INFERENCE_INVOKE: RiskLevel.L0,
    Action.TOOL_EXECUTE: RiskLevel.L1,
    Action.STATE_CHANGE: RiskLevel.L2,
    Action.CONFIGURATION_CHANGE: RiskLevel.L2,
    Action.SECURITY_CHANGE: RiskLevel.L3,
    Action.INFRASTRUCTURE_CHANGE: RiskLevel.L3,
    Action.FINANCIAL_ACTION: RiskLevel.L3,
    Action.EXTERNAL_PROVIDER_CALL: RiskLevel.L4,
    Action.PROHIBITED: RiskLevel.L4,
}


def is_state_changing(action: Action) -> bool:
    return ACTION_RISK[action] in {RiskLevel.L2, RiskLevel.L3, RiskLevel.L4}
