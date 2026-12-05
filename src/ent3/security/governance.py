"""L0–L4 governance labels and safe initial execution constraints."""

from pydantic import BaseModel, ConfigDict, model_validator

from ent3.security.actions import RiskLevel


class ExecutionConstraints(BaseModel):
    """Approved task posture; no field grants authority by itself."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    read_only_tasks_only: bool = True
    state_changing_actions_enabled: bool = False
    external_model_providers_enabled: bool = False
    untrusted_tool_execution_enabled: bool = False
    minimum_risk_level: RiskLevel = RiskLevel.L0
    maximum_risk_level: RiskLevel = RiskLevel.L0

    @model_validator(mode="after")
    def preserve_read_only_posture(self) -> "ExecutionConstraints":
        if self.read_only_tasks_only and self.state_changing_actions_enabled:
            raise ValueError("read-only posture cannot enable state-changing actions")
        return self

    def permits(self, risk_level: RiskLevel) -> bool:
        """Return whether the baseline permits the risk tier; this is not authorization."""
        ordered = list(RiskLevel)
        return (
            ordered.index(self.minimum_risk_level)
            <= ordered.index(risk_level)
            <= ordered.index(self.maximum_risk_level)
        )
