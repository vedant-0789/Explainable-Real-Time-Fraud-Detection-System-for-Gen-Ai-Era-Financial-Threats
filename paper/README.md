# Paper

**Status: structured draft, not submission-ready.**

Every number is generated. Nothing is typed by hand into `main.tex`: inline
figures come from `generated/macros.tex` and tables are `\input` from
`generated/`. If an experiment has not been run, the build fails rather than
quoting a stale value.

## Build

```powershell
..\.venv\Scripts\python.exe ..\scripts\11_paper_tables.py
```

```powershell
pdflatex main; bibtex main; pdflatex main; pdflatex main
```

You need a LaTeX distribution (MiKTeX on Windows). `IEEEtran.cls` is in most
distributions; otherwise download it from the IEEE author-templates page.

## Before submitting

- [ ] **Section II (Related Work) is a placeholder.** Expand to prose from
      `docs/RELATED_WORK.md` and state precisely what is new relative to the
      five closest works.
- [ ] **`refs.bib` is a stub.** Every entry must be verified against the
      publisher's own page before it goes in.
- [ ] **AI-assistance disclosure.** IEEE policy requires disclosing AI tools
      used in preparing a manuscript. The section is in `main.tex` — complete
      it honestly and specifically. Do not delete it.
- [ ] Run a similarity/plagiarism check.
- [ ] Guide's review.
- [ ] Replace the author block.
- [ ] Shortlist venues and check deadlines, fees and indexing on the
      conference's **own** site, not an aggregator.

## What this draft does not yet have

- RQ-d (robustness to LLM-paraphrased scam scripts) — not measured.
- RQ-e (explanation faithfulness) — not measured.
- A user study — not run.

These are stated as limitations in the paper rather than omitted.
