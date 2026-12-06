"""Backward-compatible import path.

Prefer::

    from predict_then_compile import PolicyCompiler
"""

from predict_then_compile.policy_compiler import (  # noqa: F401
    DEFAULT_POLICY_PATH,
    MOST_RESTRICTIVE,
    OFFICIAL_POLICY_MD,
    ORACLE_COUNTS,
    VALID_INTERVENTIONS,
    CompileResult,
    FiredRule,
    PolicyCompiler,
    compile_dataset,
    count_interventions,
)
