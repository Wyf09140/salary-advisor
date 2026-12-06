"""Display helpers shared by the notch UI's API. Owner: Sophak."""

_LABELS = {
    "sql": "SQL", "javascript": "JavaScript / TypeScript", "cpp": "C++", "go": "Go", "aws": "AWS",
    "gcp": "Google Cloud", "power_bi": "Power BI", "nlp": "NLP", "llm": "LLMs", "git": "Git",
}


def skill_label(skill: str) -> str:
    """Display name for a canonical skill key from config/skills.yaml."""
    return _LABELS.get(skill, skill.replace("_", " ").capitalize())
