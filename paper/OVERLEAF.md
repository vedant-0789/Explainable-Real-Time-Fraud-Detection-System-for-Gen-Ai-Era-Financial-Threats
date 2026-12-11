# Building this paper on Overleaf

Upload `aegisx-paper-overleaf.zip` (New Project → Upload Project). Everything
the document needs is inside it; `IEEEtran.cls` is already provided by
Overleaf, so there is nothing to install.

Set the compiler to **pdfLaTeX** and the bibliography tool to **BibTeX**
(Menu → Settings). Overleaf runs the full cycle automatically, so one click
on Recompile is enough. If references show as `[?]`, hit Recompile once more
— BibTeX needs a second pass to resolve.

## What is in the zip

```
main.tex                      the paper
refs.bib                      21 verified references
generated/macros.tex          every inline number, bound to results/
generated/table_*.tex         5 tables
generated/figures/*.pdf       7 figures
```

## Nothing here is typed by hand

Every number in the text comes from `generated/macros.tex`, every table from
`generated/table_*.tex`, and every figure from `generated/figures/`. All of
them are produced by scripts in the repository from `results/`:

```bash
python scripts/04_experiments.py     # produces results/experiments.json (~95 min)
python scripts/11_paper_tables.py    # tables + macros
python scripts/16_figures.py         # figures
python scripts/17_check_paper.py     # pre-flight: refs, labels, macros, files
python scripts/15_check_citations.py --online   # re-verify every citation
```

If you change a result, re-run 11 and 16 and re-upload `generated/`. Do not
edit anything under `generated/` by hand — it is overwritten, and a number
edited there would no longer match the experiment that produced it.

## Before you submit

- **Replace the author block.** It is still the anonymous placeholder, and
  `scripts/17_check_paper.py` warns about this until you fix it.
- **Complete the AI-assistance acknowledgement honestly.** IEEE policy
  requires disclosure of tools used in preparing the manuscript. This draft
  was prepared with AI assistance; the section is already there, so fill it
  in rather than deleting it.
- **Read the sources before defending the Related Work prose.** Each citation
  was verified to exist and to be described accurately, which is not the same
  as having read it.
- **Run a similarity check**, and get your guide's review.

## One thing that has never been checked

**This document has never been compiled.** There was no LaTeX toolchain on
the development machine, so cross-references, `\input` targets, figure paths,
macros and environment balance were verified by `scripts/17_check_paper.py`
instead. That script cannot see a TikZ syntax error, a missing package, or a
float that will not place.

So the first Overleaf compile is a real test, not a formality. If it fails,
the likely causes in order are: the TikZ architecture figure in Section IV
(it uses `arrows.meta`, `positioning`, `fit` and `backgrounds`), float
crowding from eight figures and five tables in a two-column layout, and
`algorithm` interacting with IEEEtran's column breaks.
