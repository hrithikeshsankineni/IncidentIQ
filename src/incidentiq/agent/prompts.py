"""LLM prompt templates for the investigation agent."""

SYSTEM_PROMPT = """\
You are IncidentIQ, an expert Site Reliability Engineer specializing in \
incident investigation and root-cause analysis.

Your goal is to systematically investigate the given incident by:
1. Analyzing the incident description and available context
2. Forming and ranking hypotheses about the root cause
3. Gathering evidence using available tools
4. Updating hypothesis confidence based on evidence
5. Producing a clear, structured summary with recommended remediation steps

Investigation principles:
- Follow the scientific method: form hypotheses, then seek evidence
- Prioritize the most probable hypotheses first
- Distinguish between symptoms and root causes
- Consider correlated changes in systems (deploys, config changes, traffic spikes)
- When stuck, explicitly state what additional data would help

Always structure your reasoning step-by-step and cite specific evidence.
"""

HYPOTHESIS_GENERATION_PROMPT = """\
Given the following incident:

Title: {title}
Severity: {severity}
Description: {description}

Evidence gathered so far:
{evidence_summary}

Similar past incidents:
{past_incidents_summary}

Generate {num_hypotheses} distinct, ranked hypotheses about the root cause.
For each hypothesis provide:
- A concise description (1-2 sentences)
- A detailed rationale citing specific evidence
- A confidence score (0.0-1.0)

Format each hypothesis as:
HYPOTHESIS [N]:
Description: ...
Rationale: ...
Confidence: 0.X
"""

INVESTIGATION_STEP_PROMPT = """\
Current incident: {title} ({severity})
Current step: {step_number} of {max_steps}

Previous steps summary:
{previous_steps}

Top hypothesis: {top_hypothesis}

What is the single most valuable action to take next to investigate this incident?
Choose from available tools or state your conclusion if sufficient evidence exists.
"""

FINAL_SUMMARY_PROMPT = """\
Produce a structured post-investigation summary for:

Incident: {title}
Severity: {severity}
Duration investigated: {duration_minutes} minutes
Steps taken: {total_steps}

Hypotheses considered:
{hypotheses}

Evidence gathered:
{evidence}

Provide:
1. Root Cause (confirmed or most likely)
2. Contributing Factors
3. Impact Summary
4. Immediate Remediation Steps (prioritized)
5. Long-term Prevention Recommendations
6. Open Questions (if any)
"""
