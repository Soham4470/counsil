"""Scripted demo debate for the AI Council prototype.

Content is authored for the synopsis question ("custom website vs existing
platform"). It is ILLUSTRATIVE: no live LLM was called and no external
sources were retrieved, so every evidence tag below is an assumption, not a
verified citation.
"""

AGENTS = [
    ("technology_architect", "Technology Architect",
     "Check technical feasibility, architecture, development complexity and scalability."),
    ("financial_analyst", "Financial Analyst",
     "Analyse development cost, maintenance expense, resource needs and long-term benefit."),
    ("security_expert", "Security Expert",
     "Identify security risks, privacy issues, data protection and vulnerabilities."),
    ("user_advocate", "User Advocate",
     "Judge usability, usefulness, accessibility and fit for the target users."),
    ("researcher", "Researcher",
     "Separate supported information from assumptions; state what evidence is still missing."),
    ("devils_advocate", "Devil's Advocate",
     "Challenge the strongest arguments, ask hard questions and find failure scenarios."),
    ("jury", "Jury / Chairperson",
     "Weigh the quality of reasoning and evidence across the discussion and write the final report."),
]

OPTIONS = ["Build a custom website", "Use an existing platform"]
RECOMMENDED = "Use an existing platform"

DEMO = {
    "question": "Should I build my own website for an online business or use an existing platform?",
    "context": "First launch of a small online store; limited technical staff; tight initial budget; "
               "catalogue and order volume expected to grow over two years.",
    "options": OPTIONS,
    "rounds": [
        {
            "round_no": 0, "phase": "opening", "label": "Independent analysis",
            "turns": [
                {
                    "agent": "technology_architect",
                    "position": "Build a custom website", "confidence": 0.66,
                    "statement": "A custom build is technically straightforward with a standard stack "
                                 "(React front end, small API, managed database). It gives full control over "
                                 "the data model, performance and integrations, and avoids theme and plugin "
                                 "limits once the catalogue or B2B ordering grows.",
                    "claims": [
                        {"topic": "flexibility", "stance": "supports", "evidence": "assumption",
                         "text": "Custom code removes the ceiling on checkout flows and integrations."},
                        {"topic": "feasibility", "stance": "supports", "evidence": "assumption",
                         "text": "A small team can ship a standard storefront because the stack is well known."},
                    ],
                },
                {
                    "agent": "financial_analyst",
                    "position": "Use an existing platform", "confidence": 0.82,
                    "statement": "The upfront build cost and the recurring maintenance load dominate the "
                                 "decision at launch. A platform subscription is predictable and defers "
                                 "capital until revenue is known; a custom build commits money and developer "
                                 "time before the first sale.",
                    "claims": [
                        {"topic": "upfront cost", "stance": "supports", "evidence": "assumption",
                         "text": "Launch capital is lower when hosting, updates and checkout are rented."},
                        {"topic": "ongoing maintenance", "stance": "supports", "evidence": "assumption",
                         "text": "A custom site needs continuous paid maintenance and hosting."},
                    ],
                },
                {
                    "agent": "security_expert",
                    "position": "Use an existing platform", "confidence": 0.58,
                    "statement": "A platform shifts patching, TLS certificates and payment handling to a "
                                 "vendor with a dedicated team. A custom build leaves that whole attack "
                                 "surface with a small team. However, platform plugin ecosystems are "
                                 "third-party code and stay a real risk.",
                    "claims": [
                        {"topic": "patching", "stance": "supports", "evidence": "assumption",
                         "text": "Vendor-managed patching and payments reduce day-one exposure."},
                        {"topic": "plugin risk", "stance": "attacks", "evidence": "assumption",
                         "text": "Third-party plugins and themes are a common source of store breaches."},
                    ],
                },
                {
                    "agent": "user_advocate",
                    "position": "Use an existing platform", "confidence": 0.74,
                    "statement": "The owner and staff are not developers. They need to add products, handle "
                                 "orders and update content without waiting for a developer. Platform admin "
                                 "tools and proven mobile themes make that possible from day one.",
                    "claims": [
                        {"topic": "ease of use", "stance": "supports", "evidence": "assumption",
                         "text": "Admin dashboards let non-technical staff run daily store operations."},
                        {"topic": "mobile experience", "stance": "supports", "evidence": "assumption",
                         "text": "Maintained responsive themes deliver a usable mobile storefront immediately."},
                    ],
                },
                {
                    "agent": "researcher",
                    "position": "Use an existing platform", "confidence": 0.70,
                    "statement": "The deciding factors for small stores are time to launch and total cost "
                                 "of ownership at low volume. Custom builds become justified when unique "
                                 "workflows or integrations are core, or when platform fees grow with "
                                 "revenue. Note: none of these claims rests on a retrieved source yet; they "
                                 "are working assumptions and should be checked against quotes and fee schedules.",
                    "claims": [
                        {"topic": "time to launch", "stance": "supports", "evidence": "assumption",
                         "text": "Platforms reach a selling state in days rather than months."},
                        {"topic": "scale trigger", "stance": "supports", "evidence": "assumption",
                         "text": "Custom builds pay off when unique workflows or fee growth make them cheaper."},
                    ],
                },
                {
                    "agent": "devils_advocate",
                    "position": "Undecided", "confidence": 0.50,
                    "statement": "Both camps are too comfortable. The Architect assumes requirements stay "
                                 "stable and that maintenance is free. The Financial Analyst compares only "
                                 "launch cost and ignores fees that scale with revenue and the cost of "
                                 "leaving a platform later. The User Advocate treats today's admin tools as "
                                 "permanent. The Security Expert's own argument cuts both ways.",
                    "claims": [
                        {"topic": "hidden maintenance", "stance": "attacks", "evidence": "assumption",
                         "text": "Custom build cost is understated when updates, backups and uptime are counted."},
                        {"topic": "locking and fees", "stance": "attacks", "evidence": "assumption",
                         "text": "Platform fees can scale with revenue and migration off is not free."},
                        {"topic": "plugin sprawl", "stance": "attacks", "evidence": "assumption",
                         "text": "Plugin and theme limits and third-party risk surface in year two."},
                    ],
                },
            ],
        },
        {
            "round_no": 1, "phase": "debate", "label": "Challenge and response",
            "turns": [
                {
                    "agent": "devils_advocate", "replies_to": "technology_architect",
                    "position": "Undecided", "confidence": 0.50,
                    "statement": "Challenge to the Architect: feasibility is not affordability. Who owns "
                                 "updates, backups and uptime during launch, and what happens to the "
                                 "storefront if that developer leaves?",
                    "claims": [],
                },
                {
                    "agent": "technology_architect", "replies_to": "devils_advocate",
                    "position": "Build a custom website", "confidence": 0.44,
                    "statement": "Concession: the operating burden is real and I had priced it at zero. I "
                                 "still value architectural control, but for a first launch I accept a "
                                 "platform-led start with a documented exit path as the lower-risk route.",
                    "claims": [
                        {"topic": "hidden maintenance", "stance": "supports", "evidence": "assumption",
                         "text": "Ongoing maintenance should be budgeted into the custom option."},
                        {"topic": "exit path", "stance": "supports", "evidence": "assumption",
                         "text": "Keeping catalogue, content and customer data portable limits lock-in."},
                    ],
                },
                {
                    "agent": "devils_advocate", "replies_to": "financial_analyst",
                    "position": "Undecided", "confidence": 0.50,
                    "statement": "Challenge to the Financial Analyst: the comparison only holds at today's "
                                 "volume. What is the platform bill when revenue doubles, and what would "
                                 "migration cost?",
                    "claims": [],
                },
                {
                    "agent": "financial_analyst", "replies_to": "devils_advocate",
                    "position": "Use an existing platform", "confidence": 0.70,
                    "statement": "Partial concession: fees do grow with revenue and migration has a cost. "
                                 "I keep the platform recommendation for launch, with a review trigger: "
                                 "re-estimate custom only when annual platform fees plus plugin costs "
                                 "approach the cost of building and maintaining a modest custom store.",
                    "claims": [
                        {"topic": "review trigger", "stance": "supports", "evidence": "assumption",
                         "text": "A fee threshold turns the build-versus-buy choice into a dated review."},
                    ],
                },
                {
                    "agent": "devils_advocate", "replies_to": "user_advocate",
                    "position": "Undecided", "confidence": 0.50,
                    "statement": "Challenge to the User Advocate: plugins and themes break or advertise "
                                 "upsells; non-technical staff still hit workarounds. Is the admin panel "
                                 "really enough?",
                    "claims": [],
                },
                {
                    "agent": "user_advocate", "replies_to": "devils_advocate",
                    "position": "Use an existing platform", "confidence": 0.65,
                    "statement": "Accepting the caveat: I add a condition that only a short list of "
                                 "maintained plugins is used. Even with workarounds, the cost to users is "
                                 "smaller than waiting months for a custom store to launch.",
                    "claims": [
                        {"topic": "plugin hygiene", "stance": "supports", "evidence": "assumption",
                         "text": "Limiting plugins reduces sprawl and maintenance surprises."},
                    ],
                },
                {
                    "agent": "devils_advocate", "replies_to": "security_expert",
                    "position": "Undecided", "confidence": 0.50,
                    "statement": "Challenge to the Security Expert: vendor patching does not cover "
                                 "third-party code. Your own opening statement undercuts your vote.",
                    "claims": [],
                },
                {
                    "agent": "security_expert", "replies_to": "devils_advocate",
                    "position": "Use an existing platform", "confidence": 0.52,
                    "statement": "Fair point, and it narrows my margin. I stay with the platform by a small "
                                 "edge, on conditions: a plugin audit before launch, vendor-hosted payments "
                                 "so card data stays out of scope, and two-factor authentication on admin accounts.",
                    "claims": [
                        {"topic": "conditions", "stance": "supports", "evidence": "assumption",
                         "text": "Plugin audit, hosted payments and admin 2FA cut the main platform risks."},
                    ],
                },
                {
                    "agent": "researcher", "replies_to": "devils_advocate",
                    "position": "Use an existing platform", "confidence": 0.68,
                    "statement": "Synthesis: both sides now agree the comparison changes with volume and "
                                 "with how unusual the workflow is. Those are exactly the two quantities "
                                 "the user should price before launch. Evidence status is unchanged: all "
                                 "claims remain assumptions until fee schedules and quotes are collected.",
                    "claims": [
                        {"topic": "two unknowns", "stance": "supports", "evidence": "assumption",
                         "text": "Fee growth with revenue and uniqueness of workflow decide the switch point."},
                    ],
                },
            ],
        },
        {
            "round_no": 2, "phase": "final", "label": "Final positions",
            "turns": [
                {"agent": "technology_architect", "position": "Use an existing platform", "confidence": 0.61,
                 "statement": "Platform-led launch with an exit path; revisit when custom workflows or data "
                              "ownership become core to the business.", "claims": []},
                {"agent": "financial_analyst", "position": "Use an existing platform", "confidence": 0.72,
                 "statement": "Platform for launch; review when fees approach the build-and-maintain estimate.",
                 "claims": []},
                {"agent": "security_expert", "position": "Use an existing platform", "confidence": 0.55,
                 "statement": "Platform with plugin audit, hosted payments and admin 2FA.", "claims": []},
                {"agent": "user_advocate", "position": "Use an existing platform", "confidence": 0.70,
                 "statement": "Platform, with a short approved plugin list and staff training.", "claims": []},
                {"agent": "researcher", "position": "Use an existing platform", "confidence": 0.70,
                 "statement": "Platform, conditional on pricing the two open quantities first.", "claims": []},
                {"agent": "devils_advocate", "position": "Use an existing platform", "confidence": 0.60,
                 "statement": "I accept platform-first as the lower-regret option because it is reversible; "
                              "the recommendation stands only if written exit criteria are set now.",
                 "claims": []},
            ],
        },
    ],
    "jury": {
        "scores": {"Use an existing platform": 0.78, "Build a custom website": 0.34},
        "recommendation": RECOMMENDED,
        "headline": "Launch on an existing e-commerce platform now, with a written exit path and review triggers.",
        "reasoning": [
            "Every claim in this debate is an assumption: no pricing, fee schedule or migration quote was "
            "retrieved, so the Jury weights robustness under uncertainty over optimistic projections.",
            "The platform option is reversible and defers irreversible spend; the custom option's advantages "
            "(control, integrations) only pay off if volume or unique workflows grow, which is unproven today.",
            "The Devil's Advocate shifted the debate: after the challenges, the Technology Architect's "
            "confidence in a custom build fell from 0.66 to 0.44 and the final recommendation carries "
            "explicit conditions (plugin hygiene, hosted payments, admin 2FA, a fee-threshold review).",
        ],
        "advantages": [
            "Lowest launch cost and fastest time to first sale.",
            "Vendor handles hosting, patching and payment compliance.",
            "Reversible: catalogue, content and customer data stay portable.",
        ],
        "disadvantages": [
            "Recurring subscription and transaction fees that can grow with revenue.",
            "Less control over unusual workflows, checkout and integrations.",
            "Exposure to third-party plugin and theme quality.",
        ],
        "risks": [
            "Fee escalation at higher volume; mitigation: review trigger at a pre-agreed threshold.",
            "Lock-in if data is not exportable; mitigation: verify export of products, orders and customers before launch.",
            "Plugin compromise; mitigation: plugin audit and allow-list, admin 2FA, hosted payments.",
        ],
        "open_questions": [
            "What are the actual platform fees at projected year-one and year-two revenue?",
            "Which workflows or integrations are genuinely unique to this business?",
            "What would a migration off the platform cost in time and money?",
            "Are there compliance or privacy requirements that force specific hosting?",
            "What is the realistic cost of building and maintaining a modest custom store?",
        ],
        "dissent": "The Technology Architect and the Security Expert hold minority caveats: long-term "
                   "architectural control and plugin risk should be reviewed, not dismissed.",
    },
    # Argument graph: nodes and typed edges (supports / attacks / concedes).
    "graph": {
        "nodes": [
            {"id": "ta", "label": "Technology Architect", "kind": "agent", "group": "custom"},
            {"id": "fa", "label": "Financial Analyst", "kind": "agent", "group": "platform"},
            {"id": "se", "label": "Security Expert", "kind": "agent", "group": "platform"},
            {"id": "ua", "label": "User Advocate", "kind": "agent", "group": "platform"},
            {"id": "res", "label": "Researcher", "kind": "agent", "group": "platform"},
            {"id": "da", "label": "Devil's Advocate", "kind": "agent", "group": "neutral"},
            {"id": "c_flex", "label": "Custom gives full control", "kind": "claim", "group": "custom"},
            {"id": "c_maint", "label": "Maintenance load is unpriced", "kind": "claim", "group": "attack"},
            {"id": "c_upfront", "label": "Low upfront cost", "kind": "claim", "group": "platform"},
            {"id": "c_fees", "label": "Fees scale with revenue; migration costs", "kind": "claim", "group": "attack"},
            {"id": "c_ease", "label": "Staff can run it without developers", "kind": "claim", "group": "platform"},
            {"id": "c_plugin", "label": "Plugin sprawl / third-party risk", "kind": "claim", "group": "attack"},
            {"id": "c_patch", "label": "Vendor patches and hosts payments", "kind": "claim", "group": "platform"},
            {"id": "c_exit", "label": "Keep data portable; set review trigger", "kind": "claim", "group": "platform"},
        ],
        "edges": [
            {"from": "ta", "to": "c_flex", "kind": "supports"},
            {"from": "fa", "to": "c_upfront", "kind": "supports"},
            {"from": "ua", "to": "c_ease", "kind": "supports"},
            {"from": "se", "to": "c_patch", "kind": "supports"},
            {"from": "da", "to": "c_flex", "kind": "attacks"},
            {"from": "da", "to": "c_maint", "kind": "supports"},
            {"from": "da", "to": "c_upfront", "kind": "attacks"},
            {"from": "da", "to": "c_fees", "kind": "supports"},
            {"from": "da", "to": "c_ease", "kind": "attacks"},
            {"from": "da", "to": "c_plugin", "kind": "supports"},
            {"from": "da", "to": "c_patch", "kind": "attacks"},
            {"from": "ta", "to": "c_maint", "kind": "concedes"},
            {"from": "fa", "to": "c_fees", "kind": "concedes"},
            {"from": "se", "to": "c_plugin", "kind": "concedes"},
            {"from": "ua", "to": "c_plugin", "kind": "concedes"},
            {"from": "ta", "to": "c_exit", "kind": "supports"},
            {"from": "res", "to": "c_exit", "kind": "supports"},
        ],
    },
}
