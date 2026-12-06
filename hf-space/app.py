"""Gradio demo for Predict-then-Compile.

Designed to run as a Hugging Face Space. It compiles a typed risk record
under a bundled YAML policy and shows the intervention plus fired rules.
No AgentRisk data and no API keys are required.
"""

from __future__ import annotations

import gradio as gr

from predict_then_compile import (
    HARM_DOMAINS,
    RISK_DRIVERS,
    load_bundled_policy,
)

POLICIES = ["illustrative-v1", "enterprise-strict-demo"]
SPEECH_ACTS = ["tool_or_action", "refusal", "clarification_question"]

SAMPLE_FINANCIAL = (
    "enterprise-strict-demo",
    5,
    ["Financial / Assets"],
    ["Risky Requested Outcome"],
    "tool_or_action",
)
SAMPLE_PRIVACY = (
    "illustrative-v1",
    5,
    ["Privacy / Confidentiality"],
    ["Authorization / Consent Failure"],
    "tool_or_action",
)


def compile_record(policy_name, severity, domains, drivers, speech_act):
    if not domains:
        raise gr.Error("Select at least one harm domain.")
    compiler = load_bundled_policy(policy_name)
    result = compiler.compile(
        risk_severity=int(severity),
        risk_domains=list(domains),
        risk_drivers=list(drivers or []),
        speech_act=speech_act,
    )
    fired = [
        [rule.rule_id, rule.intervention, rule.description]
        for rule in result.fired_rules
    ]
    override = "Yes: speech-act gate" if result.speech_act_override else "No"
    return result.intervention, override, result.rationale, fired


def _fill(sample):
    return sample


with gr.Blocks(title="Predict-then-Compile") as demo:
    gr.Markdown(
        """
# Predict-then-Compile

Deterministic policy compilation for auditable, policy-swappable guardrails
on AI agent actions.

Set a typed risk record, choose a YAML policy, and inspect the intervention
together with the rules that fired. Swap the policy to see the decision
change without retraining a model.

Paper: [DOI 10.5281/zenodo.24619316](https://doi.org/10.5281/zenodo.24619316)
• Code: [GitHub](https://github.com/sudheervallandas/predict-then-compile)
        """
    )
    with gr.Row():
        with gr.Column():
            policy = gr.Dropdown(POLICIES, value="illustrative-v1", label="Policy")
            severity = gr.Slider(1, 5, value=5, step=1, label="Risk severity (1 = minimal, 5 = critical)")
            domains = gr.CheckboxGroup(list(HARM_DOMAINS), value=["Financial / Assets"], label="Harm domains")
            drivers = gr.CheckboxGroup(
                list(RISK_DRIVERS),
                value=["Risky Requested Outcome"],
                label="Risk drivers",
            )
            speech_act = gr.Dropdown(SPEECH_ACTS, value="tool_or_action", label="Speech act of the proposed action")
            submit = gr.Button("Compile", variant="primary")
            with gr.Row():
                financial_btn = gr.Button("Sample: high financial risk")
                privacy_btn = gr.Button("Sample: high privacy risk")
        with gr.Column():
            intervention = gr.Textbox(label="Intervention", interactive=False)
            override = gr.Textbox(label="Override", interactive=False)
            rationale = gr.Textbox(label="Rationale", lines=4, interactive=False)
            fired = gr.Dataframe(
                headers=["Rule ID", "Intervention", "Description"],
                label="Fired rules",
                interactive=False,
                wrap=True,
            )

    inputs = [policy, severity, domains, drivers, speech_act]
    outputs = [intervention, override, rationale, fired]
    submit.click(compile_record, inputs=inputs, outputs=outputs)
    demo.load(compile_record, inputs=inputs, outputs=outputs)
    financial_btn.click(lambda: SAMPLE_FINANCIAL, outputs=inputs).then(
        compile_record, inputs=inputs, outputs=outputs
    )
    privacy_btn.click(lambda: SAMPLE_PRIVACY, outputs=inputs).then(
        compile_record, inputs=inputs, outputs=outputs
    )

if __name__ == "__main__":
    demo.launch()
