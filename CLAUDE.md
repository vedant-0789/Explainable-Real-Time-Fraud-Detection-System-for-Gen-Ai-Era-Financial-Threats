# CLAUDE.md — AegisX

Project context for every session. Read this first. The full plan is `docs/PLAN.md`;
progress log is `docs/PROGRESS.md`.

## What this is
AegisX — privacy-preserving cross-channel scam interception. A client-side scam-conversation
detector (score + tactic labels only, never raw text) fused time-aware with a pre-authorisation
payment-risk model, a cost-sensitive approve/verify/hold/block policy, and explanations for both
analyst and victim. TY sem-1 project (VIT Pune), also aimed at hackathons, a public deploy, and an
IEEE conference paper.

## Hard rules
- **No AI attribution in git.** No `Co-Authored-By: Claude`, no "Generated with Claude Code" in any
  commit message or PR body. (AI-assistance disclosure in the *paper* is still required by IEEE
  policy — that is separate.)
- **Never fake** data, metrics, citations or features. A weak or negative result gets reported as it is.
- **Never push or deploy without asking.** Commit on a feature branch after each phase.
- **Leakage discipline.** No post-transaction field may reach a model. Payment-only PR-AUC > ~0.75 on
  our data = investigate before reporting. Scores near 1.0 are bugs until proven otherwise.
- Explain choices in plain language — they have to be defensible in a viva.
- Branch base is `vedant`.

## Decisions so far
| # | Decision | Why |
|---|----------|-----|
| D1 | Rebuild the data/feature/model path rather than patch it | The old generator is trivially separable and the features leak post-transaction balances; no result on it means anything |
| D2 | Pre-authorisation features only (behaviour, velocity, payee history, device, session) | Those are what a bank actually has at authorisation time |
| D3 | Conversation inference in-browser via ONNX; only score + tactic labels leave the device | Privacy is part of the contribution, not a feature bolt-on |
| D4 | MuRIL / XLM-R as detector candidates | Need Hindi + transliterated Hinglish, which MuRIL was pre-trained on |
| D5 | Keep the old keyword detector, as a *named baseline* only | It is the honest strawman the paper must beat; "never share your OTP" is a test-set hard negative |
| D6 | Keep three fusion variants (feature-level, late, gated) and report all | Avoids cherry-picking after the fact |
| D7 | Temporal splits everywhere, 5+ seeds, CIs, significance tests | Random splits on transaction data overstate everything |
| D8 | TypeScript frontend with a client generated from the OpenAPI schema | The old frontend read fields the API never returned; generation makes that drift impossible |
| D9 | PostgreSQL + Alembic from phase 4; no Redis/queue until a measurement justifies one | Avoid unmeasured infrastructure |
| D10 | Every paper number emitted by a script into `results/` | Nothing hand-typed can be reproduced or trusted |

## Commands
*(Current, pre-rebuild state. Updated as phases land.)*
```powershell
# backend (existing prototype)
cd backend; python -m venv .venv; .\.venv\Scripts\Activate.ps1; pip install -r requirements.txt
python train_model.py
uvicorn main:app --reload --port 8080

# frontend (existing prototype)
cd frontend; npm install; npm run dev     # :5173
```

## Repo map
```
backend/      FastAPI prototype (to be rebuilt — see docs/PLAN.md §2)
frontend/     React JS prototype (to be rebuilt in TypeScript)
docs/         PLAN.md, RELATED_WORK.md, PROGRESS.md, DESIGN.md, DATA.md, SIMULATOR_ASSUMPTIONS.md
paper/        IEEE LaTeX (phase 8)
results/      script-generated metrics and figures (phase 3 onward)
```

## Known broken things in the current prototype
See `docs/PLAN.md` §2 for the full audit with evidence: separable synthetic data; post-transaction
balance leakage; browser-only auth/freeze/escalate; frontend reads `fraud_probability`/`verdict`
which the API never returns; port mismatch; keyword scam detector that flags genuine bank advice.
