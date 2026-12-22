"""Narration + pacing script for the PawPulse demo video (target <= 180 s).

Text is spoken by the neural TTS voice in synth_demo_voice.py (Microsoft Edge
en-US-AvaMultilingualNeural by default). Segment `id` values map to actions in
record_demo.py. Keep the wording natural and conversational; use numbers and
product names as a human presenter would say them.
"""

SEGMENTS = [
    {
        "id": "01_welcome",
        "text": (
            "Every ringgit reaches a rescue before the deadline. This is PawPulse, an AI-guided "
            "micro-fundraising engine for PetFinder dot my rescuers, built on four calibrated "
            "machine-learning models."
        ),
    },
    {
        "id": "02_digest",
        "text": (
            "Let's start with the donor. Our hybrid propensity and amount models rank the three "
            "missions this donor is most likely to complete, each with an expected gift in ringgit."
        ),
    },
    {
        "id": "03_feed",
        "text": (
            "The feed is ranked by the stall model, putting pets most likely to wait more than "
            "thirty days first, with readable reasons. Search, species chips, and status filters "
            "make missions easy to browse."
        ),
    },
    {
        "id": "04_donate",
        "text": (
            "Donating takes one step. Fifty ringgit, plus an optional two percent top-up, goes "
            "through a simulated FPX hook into escrow. And if the mission misses its deadline, the "
            "donor is refunded automatically."
        ),
    },
    {
        "id": "05_studio",
        "text": (
            "Now the rescuer side. This verified rescue asks for 450 ringgit. The funding ensemble "
            "scores 99 candidate goals, never recommends one below 55 percent probability, and picks "
            "the goal that maximises expected released funds: 300 ringgit, lifting completion odds "
            "from 42 to 70 percent. Counterfactual hints show what else would help, like adding a "
            "video or a sponsor match."
        ),
    },
    {
        "id": "06_publish",
        "text": (
            "Publish, and the Fraud Shield clears this rescuer instantly, so the mission goes live "
            "in the donor feed."
        ),
    },
    {
        "id": "07_redflag",
        "text": (
            "Now a fraud test: a brand-new account, six campaigns in thirty days, reused photos, "
            "and forty donations an hour. The hybrid of supervised learning and anomaly detection "
            "blocks it with a risk score above ninety and nine explainable rules."
        ),
    },
    {
        "id": "08_community",
        "text": (
            "Community challenges reward verified sharing and original rescue stories. Nonces, "
            "dwell time, honeypots, rate limits, and spam filters keep the leaderboard human."
        ),
    },
    {
        "id": "09_furkeep",
        "text": (
            "FurKeep is the premium tier. Five ringgit a month sends three ringgit to a rescue pool "
            "that the urgency model routes to the most urgent open mission, and two ringgit to "
            "operations."
        ),
    },
    {
        "id": "10a_hold",
        "text": (
            "Next, a suspicious donation of fifteen hundred ringgit is automatically held for "
            "review instead of entering escrow."
        ),
    },
    {
        "id": "10b_ops",
        "text": (
            "In Ops, an operator reviews the risk flags and approves it. The ledger shows every "
            "bucket, simulated payouts, and twenty-two applications waiting in the Fraud Shield "
            "queue."
        ),
    },
    {
        "id": "11_economics",
        "text": (
            "At one thousand active users, PawPulse raises six thousand and seventy-one ringgit a "
            "month, earns six hundred and thirty-nine, and spends seventy-two on hosting, storage, "
            "trust and safety, plus just four thousandths of a ringgit on measured CPU inference: "
            "an eighty-eight point seven percent margin."
        ),
    },
    {
        "id": "12_outro",
        "text": "PawPulse: AI that turns small pledges into funded rescues. Thank you for watching.",
    },
]
