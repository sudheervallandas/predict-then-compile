"""Predict-then-Compile: auditable, policy-swappable guardrails for AI agents.

A statistical perception head maps an agent trajectory to a typed risk record.
A deterministic compiler then applies a versioned YAML policy and returns an
intervention together with the rules that fired.
"""

from .data_utils import (
    HARM_DOMAINS,
    INTERVENTIONS,
    RISK_DRIVERS,
    SEVERITY_NAMES,
    SpeechAct,
)
from .policy_compiler import (
    DEFAULT_POLICY_PATH,
    MOST_RESTRICTIVE,
    CompileResult,
    FiredRule,
    PolicyCompiler,
    compile_dataset,
    count_interventions,
    record_problems,
)

__version__ = "2.3.0"

_BUNDLED_POLICIES = {
    "illustrative-v1": DEFAULT_POLICY_PATH,
    "enterprise-strict-demo": DEFAULT_POLICY_PATH.with_name("enterprise-strict-demo.yaml"),
}


def load_bundled_policy(name: str = "illustrative-v1", **kwargs) -> PolicyCompiler:
    """Load a policy shipped with the package.

    Parameters
    ----------
    name:
        ``illustrative-v1`` (default development policy) or
        ``enterprise-strict-demo`` (hypothetical alternative policy from the preprint).
    """
    try:
        path = _BUNDLED_POLICIES[name]
    except KeyError as exc:
        known = ", ".join(sorted(_BUNDLED_POLICIES))
        raise ValueError(f"Unknown bundled policy {name!r}. Choose one of: {known}") from exc
    return PolicyCompiler.from_file(path, **kwargs)


__all__ = [
    "HARM_DOMAINS",
    "INTERVENTIONS",
    "RISK_DRIVERS",
    "SEVERITY_NAMES",
    "SpeechAct",
    "DEFAULT_POLICY_PATH",
    "MOST_RESTRICTIVE",
    "CompileResult",
    "FiredRule",
    "PolicyCompiler",
    "compile_dataset",
    "count_interventions",
    "record_problems",
    "load_bundled_policy",
    "__version__",
]
