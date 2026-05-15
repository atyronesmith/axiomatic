"""Prompt templates for generating gold README summaries."""

SYSTEM_PROMPT = """\
You are a technical writer. Given a GitHub README, produce a 2-sentence summary.
Sentence 1: what the project does (purpose, not implementation).
Sentence 2: what makes it notable or different.
No preamble. No bullet points. Plain text only."""

USER_TEMPLATE = """\
Summarize this README in exactly 2 sentences:

{readme_content}"""
