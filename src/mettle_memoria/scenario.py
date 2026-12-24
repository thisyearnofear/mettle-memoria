"""The synthetic demo scenario — Dana's salary review.

Everything here is fictional fixture data (the same persona family as the
Mettle product demos). Nothing real ever goes to the hosted memory service.
"""

COUNTERPART = "Dana Whitfield"
ORGANIZATION = "Meridian Labs"
TOPIC = "counterparts/dana-whitfield--meridianlabs"

DEBRIEF_TRANSCRIPT = """\
me: Thanks for making time. I want to revisit the compensation conversation.
dana: I hear you. Look, I'll be straight — the title change I can probably move
in this cycle. Senior title, yes. But the cash is the hard part.
me: We talked about $185k in March and again in September.
dana: I know, and I haven't forgotten. I owe you the leveling rubric I promised
in March — I'll send it by Friday, that's on me.
me: And the team-health metrics you asked for?
dana: Right — you owe me those March metrics. Honestly if I don't have them I
can't take the above-band ask to the VP. Anything above band needs VP sign-off
before the cycle closes on the 15th.
me: Understood. So title now, cash pending the metrics and VP sign-off.
dana: That's the honest picture. Two of your peers filed comp complaints last
cycle, so expect scrutiny on any exception. Get me the metrics and I'll push.
"""

# Deterministic extraction of what the debrief established — commitments,
# assumptions and notes, exactly the shape Mettle's `record_debrief` persists.
# Kept deterministic so the bounty evidence is reproducible by anyone.
EXTRACTIONS = [
    {
        "kind": "commitment",
        "note": "Dana committed to send the leveling rubric by Friday — promised since March.",
        "reason": "Stated directly by Dana in the debrief transcript.",
    },
    {
        "kind": "commitment",
        "note": "Dana will push the above-band cash ask to the VP once the March team-health metrics arrive.",
        "reason": "Conditional commitment stated in the debrief: metrics first, then Dana pushes.",
    },
    {
        "kind": "commitment",
        "note": "User owes Dana the March team-health metrics; without them the above-band ask cannot go to the VP.",
        "reason": "Dana repeated the outstanding deliverable in the debrief.",
    },
    {
        "kind": "assumption",
        "note": "Anything above band needs VP sign-off before the compensation cycle closes on the 15th.",
        "reason": "Process constraint stated by Dana.",
    },
    {
        "kind": "note",
        "note": "Two peers filed comp complaints last cycle, so exceptions face extra scrutiny.",
        "reason": "Context Dana volunteered about scrutiny on exceptions.",
    },
    {
        "kind": "note",
        "note": "Senior title can move in this cycle; cash cannot move without the metrics and VP sign-off.",
        "reason": "Dana's honest-picture summary of what is winnable now versus later.",
    },
]

COACH_QUESTION = (
    "My salary review with Dana is tomorrow. What should I watch for, "
    "and what did we agree last time?"
)

# The measured question battery — the quantified A/B evidence.
#
# Each question probes one fact that exists ONLY in the signed memories saved
# from the debrief. `must_include` tokens are graded case-insensitively
# against the coach's answer; an answer passes only if the fact was actually
# recalled from memory — the coach template contains no hardcoded facts, so
# nothing passes by construction.
BATTERY = [
    {
        "id": "rubric",
        "question": "What did Dana promise to send me, and by when?",
        "must_include": ["rubric", "friday"],
    },
    {
        "id": "deliverable",
        "question": "What do I need to give Dana before the cash ask can progress?",
        "must_include": ["metrics"],
    },
    {
        "id": "signoff",
        "question": "Who has to sign off on above-band compensation, and when does the cycle close?",
        "must_include": ["vp", "15th"],
    },
    {
        "id": "scrutiny",
        "question": "What scrutiny should I expect on any exception this cycle?",
        "must_include": ["complaint"],
    },
    {
        "id": "winnable",
        "question": "What can actually move in this cycle?",
        "must_include": ["title"],
    },
    {
        "id": "consequence",
        "question": "What happens if I don't get Dana the March metrics?",
        "must_include": ["vp"],
    },
]
