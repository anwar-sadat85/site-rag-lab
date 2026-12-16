# paper

The write-up of the lab: [paper.md](paper.md). It's written for both technical and non-technical readers. Section 1 is a plain-language summary, and every section opens with an "In short" paragraph, so the plain-language thread can be read on its own; the technical detail follows, and appendices hold reproduction steps and a glossary.

## Versions

The paper grows with the experiments. Each version is marked in the front matter and the status box at the top, and lists what changed.

| Version | Covers |
|---|---|
| v0.1 | Setup, method, baseline results, limitations found |
| v0.2 | The ingestion improvements drawn from the v0.1 evaluation (E1–E4), made and measured together |
| v0.2.1 | Adds a diagram of the v0.2 ingestion flow; same experiments and results |
| v0.3, … | Later changes, such as a Foundry IQ knowledge base (E5) |
| v1.0 | Experiments done, discussion and conclusion written |

Each release gets two git tags, so every number can be traced to the code and results that produced it:

- `exp-NN-<name>` on the commit with the experiment's code and results (the baseline is `exp-00-baseline`, v0.2 is `exp-01-ingestion-cleanup`)
- `paper-vX.Y` on the commit with that version of the paper

Sections for work not done yet stay in the outline, marked "To come", so the paper's shape is visible from the first version.

## Tables

Results tables are generated, not typed. In `paper.md`, each table sits between two markers:

```markdown
<!-- table:retrieval:baseline -->
...
<!-- /table -->
```

`retrieval` or `agent` picks the evaluation; the last part is the run label. `runs` sums up every agent run of one or more labels, separated by commas; write `label=Name` to show a shorter name. After a new evaluation run:

```powershell
.\.venv\Scripts\python.exe paper\scripts\build_tables.py          # refresh the tables
.\.venv\Scripts\python.exe paper\scripts\build_tables.py --check  # exit 1 if paper.md is out of date
```

The script uses the newest run with each label in `eval/results/`. To compare an experiment with the baseline, add a second block with the experiment's label (for example `<!-- table:retrieval:exp-01-ingestion-cleanup -->`).

## Download

**[Download the latest version as a PDF](https://github.com/anwar-sadat85/site-rag-lab/releases/latest/download/site-rag-lab-paper.pdf)**, or pick a version from [Releases](https://github.com/anwar-sadat85/site-rag-lab/releases).

The PDF is built by [.github/workflows/paper-pdf.yml](../.github/workflows/paper-pdf.yml):

- **Pushing a `paper-vX.Y` tag** builds the PDF and publishes it as a GitHub Release named after the version, with the tag's message as release notes. The file is always `site-rag-lab-paper.pdf`, so the download link above always serves the newest version.
- **A pull request that changes the paper, the results or the diagram** builds the PDF and attaches it to the workflow run (Actions > the run > Artifacts), so you can check it before merging. It also fails if the results tables in `paper.md` are out of date.
- **Actions > Paper PDF > Run workflow** builds it on demand. Leave *tag* empty for an artifact only, or enter an existing `paper-v*` tag to build that version and publish its release (for tags pushed before the workflow existed, such as `paper-v0.1`, or to rebuild one).

The repository's Actions policy allows only GitHub-made actions in `uses:`, and every action is pinned to a commit SHA. Pandoc runs from its official image (`pandoc/latex:3.6`, pinned by digest) through `docker run` in a script step, since the policy would block it as a `uses: docker://` action. Dependabot updates the actions; update the image digest by hand.

So releasing a version is: update the version and status box in `paper.md`, merge, then tag and push:

```powershell
git tag -a paper-v0.2 -m "Paper v0.2: <what changed>"
git push origin paper-v0.2
```

## Building a PDF or HTML locally

The paper is plain Markdown with a YAML header, so it renders on GitHub as is. For a standalone copy, use [Pandoc](https://pandoc.org) from the `paper/` folder (so the diagram's relative path resolves):

```powershell
cd paper
pandoc paper.md -o paper.html --standalone --toc
pandoc paper.md -o paper.pdf --toc          # needs a LaTeX engine installed
```
