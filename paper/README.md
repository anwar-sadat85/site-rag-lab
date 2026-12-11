# paper

The write-up of the lab: [paper.md](paper.md). It's written for both technical and non-technical readers. Section 1 is a plain-language summary, and every section opens with an "In short" paragraph, so the plain-language thread can be read on its own; the technical detail follows, and appendices hold reproduction steps and a glossary.

## Versions

The paper grows with the experiments. Each version is marked in the front matter and the status box at the top, and lists what changed.

| Version | Covers |
|---|---|
| v0.1 | Setup, method, baseline results, limitations found |
| v0.2, v0.3, … | One per ingestion experiment (section 7) |
| v1.0 | Experiments done, discussion and conclusion written |

Each release gets two git tags, so every number can be traced to the code and results that produced it:

- `exp-NN-<name>` on the commit with the experiment's code and results (the baseline is `exp-00-baseline`)
- `paper-vX.Y` on the commit with that version of the paper

Sections for work not done yet stay in the outline, marked "To come", so the paper's shape is visible from the first version.

## Tables

Results tables are generated, not typed. In `paper.md`, each table sits between two markers:

```markdown
<!-- table:retrieval:baseline -->
...
<!-- /table -->
```

`retrieval` or `agent` picks the evaluation; the last part is the run label. After a new evaluation run:

```powershell
.\.venv\Scripts\python.exe paper\scripts\build_tables.py          # refresh the tables
.\.venv\Scripts\python.exe paper\scripts\build_tables.py --check  # exit 1 if paper.md is out of date
```

The script uses the newest run with each label in `eval/results/`. To compare an experiment with the baseline, add a second block with the experiment's label (for example `<!-- table:retrieval:exp-01-dedupe -->`).

## Building a PDF or HTML

The paper is plain Markdown with a YAML header, so it renders on GitHub as is. For a standalone copy, use [Pandoc](https://pandoc.org) from the `paper/` folder (so the diagram's relative path resolves):

```powershell
cd paper
pandoc paper.md -o paper.html --standalone --toc
pandoc paper.md -o paper.pdf --toc          # needs a LaTeX engine installed
```
