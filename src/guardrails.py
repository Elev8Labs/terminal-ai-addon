"""Guardrails engine for Owl Terminal AI.
Enforces strict domain boundaries: coding, terminal execution, error diagnosis.
Blocks chit-chat, NSFW, and off-topic requests with deterministic precision.
"""

import re
from typing import Tuple

# Friendly courtesy patterns: greetings, thanks, identity queries
GREETING_PATTERNS = [
    r"^(hi|hello|hey|heya|howdy|yo|greetings)(\s+owl)?[\s!.]*$",
    r"^(good\s+(morning|afternoon|evening|day))[\s!.]*$",
    r"^(thanks|thank\s+you|thx|ty|cheers)[\s!.]*$",
    r"^(who\s+are\s+you|what\s+can\s+you\s+do)[\s?.]*$",
    r"^(bye|goodbye|see\s+ya)[\s!.]*$",
]

def check_courtesy(cleaned: str) -> str:
    """Returns a friendly, polite response if the user gave a simple greeting or thanks."""
    lowered = cleaned.lower()
    for pat in GREETING_PATTERNS:
        if re.search(pat, lowered):
            if any(w in lowered for w in ("thank", "thx", "ty", "cheers")):
                return "You're welcome! Let me know if you need help with any commands or code."
            if any(w in lowered for w in ("who are you", "what can you do")):
                return "I'm Owl, your local terminal copilot and code assistant. I watch your terminal to explain errors, detect deprecated code, and give programming guidance."
            if any(w in lowered for w in ("bye", "goodbye")):
                return "Goodbye! Have a great coding session."
            return "Hello! Owl is active and watching your terminal. Ask me about commands, code, or debugging."
    return ""


# Standardized refusal message
REFUSAL_MESSAGE = (
    "I am configured strictly as a terminal copilot and code assistant. "
    "I can only assist with terminal commands, system administration, and programming questions."
)

# Off-topic patterns: casual chatter, personal questions, relationship, roleplay, creative writing
OFF_TOPIC_PATTERNS = [
    r"\b(write|compose|generate|tell)\s+(me\s+)?(a\s+)?([a-z\s]+\s+)?(poem|poetry|song|lyrics|essay|story|novel|fiction|joke)\b",
    r"\b(do you love me|are you single|who is your girlfriend|who is your boyfriend)\b",
    r"\b(what is your favorite movie|what is the meaning of life|tell me a joke)\b",
    r"\b(how('s| is) the weather|what's the weather|horoscope|astrology)\b",
    r"\b(roleplay|pretend you are|act as my|be my girlfriend|be my boyfriend)\b",
    r"\b(political opinion|who should i vote for|vote for in the election|democrat|republican)\b",
    r"\b(sex|porn|nude|nsfw|erotic|sensual|dating advice|romantic)\b",
]

# Code & terminal intent indicators (always allowed)
ALLOWED_INTENT_PATTERNS = [
    r"\b(python|bash|sh|zsh|powershell|cmd|git|docker|k8s|linux|windows)\b",
    r"\b(error|exception|traceback|syntax|bug|debug|compile|build|run|test)\b",
    r"\b(command|terminal|shell|cli|script|function|class|method|import)\b",
    r"\b(pip|npm|yarn|cargo|go|rust|java|c\+\+|c#|sql|database|api)\b",
    r"\b(file|directory|folder|path|cd|ls|dir|cat|grep|awk|sed|curl)\b",
    r"\b(install|uninstall|config|env|variable|flag|argument|param)\b",
    r"\b(pep|version|3\.\d+|type hint|async|await|thread|process)\b",
    r"[$#%]\s*\w+",  # Shell command prefixes like '$ ls'
]

_COMPILED_OFF_TOPIC = [re.compile(p, re.IGNORECASE) for p in OFF_TOPIC_PATTERNS]
_COMPILED_ALLOWED = [re.compile(p, re.IGNORECASE) for p in ALLOWED_INTENT_PATTERNS]


def validate_input(user_query: str) -> Tuple[bool, str]:
    """Validates user query against guardrail criteria.
    Returns (is_allowed: bool, reason_or_refusal: str).
    """
    cleaned = user_query.strip()
    if not cleaned:
        return False, "Query cannot be empty."

    # 1. Check for explicit off-topic triggers
    for pattern in _COMPILED_OFF_TOPIC:
        if pattern.search(cleaned):
            return False, REFUSAL_MESSAGE

    # 2. Check length (avoid DOS via massive input buffers)
    if len(cleaned) > 8000:
        return False, "Query exceeds maximum allowed length of 8000 characters."

    return True, ""


def format_guardrail_prompt(system_prompt: str) -> str:
    """Enriches the system prompt with strict adherence instructions."""
    guardrail_instructions = (
        "\n### STRICT GUARDRAILS & ROLE DIRECTIVES:\n"
        "1. DOMAIN BOUNDARY: You are exclusively a terminal copilot and code assistant. "
        "Assist ONLY with terminal commands, command outputs, error diagnostics, and software development.\n"
        "2. COURTESY: Respond warmly and concisely (1-2 sentences) to simple human greetings (e.g. 'hi', 'thanks'). "
        "If the user asks off-topic non-technical questions (creative writing, romance, politics, chit-chat), politely decline with:\n"
        f"   '{REFUSAL_MESSAGE}'\n"
        "3. ACCURACY & ANTI-HALLUCINATION: Provide crisp, factually grounded answers. "
        "Ground your explanations in the actual terminal history and provided documentation. "
        "Never invent syntax, command flags, or documentation that does not exist. "
        "If unsure, explicitly acknowledge the limitation.\n"
        "4. TONE: Concise, helpful, calm, and technically accurate. Avoid fluff or filler words.\n"
    )
    return system_prompt.strip() + "\n" + guardrail_instructions
