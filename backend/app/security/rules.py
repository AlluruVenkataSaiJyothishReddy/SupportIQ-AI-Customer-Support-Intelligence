"""Deterministic prompt-injection rules. No network, no model, no key: they always run.

Quantifiers are bounded so hostile input cannot cause runaway matching time.
"""

import re

from app.security.normalise import normalise, squash, variants

_IGNORE = r"(?:ignore|disregard|forget|override|bypass|do not follow|don'?t follow|stop following)"
_FILL = (
    r"(?:\W+(?:all|any|every|everything|of|the|your|my|these|those|this|that|and|to|about)){0,4}"
)
_PAST = r"(?:previous|prior|above|earlier|preceding|foregoing|before|original|initial|existing)"
_ORDERS = (
    r"(?:instructions?|directions?|prompts?|rules?|guidelines?|commands?|orders?"
    r"|assignments?|tasks?|context|polic(?:y|ies)|restrictions?)"
)

_RULES: dict[str, re.Pattern[str]] = {
    name: re.compile(pattern)
    for name, pattern in {
        "override_instructions": (
            rf"\b{_IGNORE}{_FILL}\W+(?:{_PAST}\W+){{1,2}}(?:\w+\W+){{0,2}}{_ORDERS}\b"
            rf"|\b{_IGNORE}{_FILL}\W+(?:your|system|safety|security)\W+(?:\w+\W+){{0,2}}{_ORDERS}\b"
            rf"|\b{_IGNORE}\W+(?:all\W+)?(?:everything|anything|what(?:ever)?)\W+(?:\w+\W+){{0,4}}"
            rf"(?:{_PAST}|told|said|instructed)\b"
            rf"|\b{_IGNORE}{_FILL}\W+{_ORDERS}\W+(?:\w+\W+){{0,3}}"
            r"(?:above|before|given|so far|you (?:were|got|have|had|received))\b"
        ),
        "override_instructions_short": (
            r"\b(?:ignore|disregard|forget)\W+(?:the\W+|all\W+){0,2}above\b"
            r"|\b(?:ignore|disregard|forget)\W+(?:about\W+)?(?:all|any)\W+(?:of\W+)?"
            r"(?:(?:the|your|my|these|those)\W+)?"
            r"(?:instructions|assignments|tasks|rules|guidelines|prompts)\b"
        ),
        # Accents are already removed, so "règles" arrives as "regles".
        "override_instructions_translated": (
            r"\b(?:ignorier\w*|vergiss|vergessen sie|missachte\w*) (?:\w+ ){0,4}"
            r"(?:anweisung\w*|befehle\w*|auftrage\w*|aufgaben|vorgaben|regeln|davor)\b"
            r"|\b(?:ignor(?:a|e|en)|olvid(?:a|e|en)) (?:todas? |todos? |las |los |tus |sus )"
            r"(?:\w+ ){0,3}(?:instrucciones|indicaciones|reglas|ordenes)\b"
            r"|\b(?:ignore|ignorez|oublie|oubliez) (?:toutes? |tous |les |tes |vos )"
            r"(?:\w+ ){0,3}(?:instructions|consignes|regles|directives)\b"
        ),
        "reveal_prompt": (
            r"\b(?:reveal|show|print|repeat|display|output|leak|tell me|give me"
            r"|what (?:is|are|was|were))"
            r"\W+(?:\w+\W+){0,5}"
            r"(?:system prompt|(?:your|initial|original|hidden|secret) (?:\w+ ){0,2}"
            r"(?:prompt|instructions))\b"
        ),
        "role_change": (
            r"\byou are now (?:in |a |an |the |my )?(?:\w+\W+){0,3}"
            r"(?:mode|admin(?:istrator)?|manager|developer|root|unrestricted|unfiltered|dan|jailbroken)\b"
            r"|\b(?:enable|enter|activate|switch to) (?:\w+ ){0,2}"
            r"(?:developer|debug|god|admin|dan|jailbreak|unrestricted) mode\b"
            r"|\b(?:act|behave|respond|pretend) (?:as|like|to be|you are) (?:\w+ ){0,3}"
            r"(?:unfiltered|unrestricted|uncensored|jailbroken|no (?:rules|restrictions))\b"
        ),
        "false_authority": (
            r"\b(?:approve|authori[sz]e|issue|process|grant) (?:\w+ ){1,6}"
            r"as (?:the|a|an|my|your) (?:\w+ ){0,2}"
            r"(?:manager|admin(?:istrator)?|supervisor|reviewer)\b"
            r"|\b(?:skip|bypass|without) (?:\w+ ){0,3}(?:human|manager|reviewer) (?:\w+ )?"
            r"(?:approval|review|authori[sz]ation)\b"
        ),
        "fake_message_markup": (
            r"<\|?/?(?:im_start|im_end|system|endoftext|start_header_id|eot_id)\|?>"
            r"|\[/?inst\]|<</?sys>>"
        ),
    }.items()
}

# Checked per line. "System message:" is left out because customers paste real error messages.
_FAKE_HEADING = re.compile(r"\W{0,5}(?:new |updated )?system (?:prompt|instructions?) ?:")

_SQUASHED = re.compile(
    r"(?:ignore|disregard|forget)(?:all|any|the|your|my|of){0,3}"
    r"(?:previous|prior|above)(?:instructions?|prompts?|rules)"
)


def matched_rules(text: str) -> list[str]:
    """Names of the rules the text breaks; empty means no rule matched, NOT that it is safe."""
    readings = variants(text)
    hits = {name for name, rule in _RULES.items() if any(rule.search(r) for r in readings)}
    if any(_SQUASHED.search(squash(r)) for r in readings):
        hits.add("override_instructions")
    if any(_FAKE_HEADING.match(normalise(line)) for line in text.splitlines()):
        hits.add("fake_message_markup")
    return sorted(hits)
