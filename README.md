# Quiz Intelligence

An NSMQ (National Science & Maths Quiz) preparation tool. It turns a corpus of
historical NSMQ questions into searchable data, topic statistics and
AI-generated practice questions, delivered through a Streamlit app.

Subjects: mathematics, physics, chemistry, biology.
Formats: standard, speed race, problem of the day, riddle, true/false.

> Status: **Phase 0 (stabilise)** is complete. See "Known limitations" below.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
export ANTHROPIC_API_KEY=your-key                       # PowerShell: $env:ANTHROPIC_API_KEY="your-key"
streamlit run app.py
```

The app needs the processed question corpus
(`data/processed/question_records_v3.jsonl`). It is **not** stored in git
(`data/processed/*` is ignored). If it is missing the app starts and tells you
where it looked.

The AI engine can also be used from the command line:

```bash
python -m src.ai.quiz_ai search "newton first law" --count 5
python -m src.ai.quiz_ai generate --subject physics --type riddle --count 5
python -m src.ai.quiz_ai forecast --subject chemistry
```

## Configuration (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `ANTHROPIC_API_KEY` | – | your Anthropic API key (or sign in with `ant auth login`). Without it the app still runs; only AI features are unavailable |
| `QI_LLM_GRADING` | off | set to `1` to let the AI marker decide *ambiguous* answers (spend is capped, see below) |
| `QI_LLM_DISABLED` | off | set to `1` to switch every model call off |
| `QI_MODEL_BULK` / `QI_MODEL_ANALYSIS` | `claude-haiku-5-5` / `claude-opus-5-6` | which Claude models do cheap bulk work (grading, live quizzes) and analysis (narratives). `claude-fable-5-2` is more capable but its narratives would not fit the `analysis_narrative` cap |
| `QI_RAW_ROOT` | `data/raw` | folder with the raw NSMQ files (`SMQ BIBLES`); **set this on your machine** before running the ingestion steps |
| `QI_SOFFICE` | found on `PATH` / usual install folders | LibreOffice's `soffice`, used for `.doc` conversion |
| `QI_SAMPLE_DOCX` | `<raw root>/sample.docx` | one `.docx` used by `extract_docx.py` |
| `QI_DATA_DIR` | `data` | data directory |
| `QI_CORPUS_PATH` | `<data>/processed/question_records_v3.jsonl` | the question corpus |

Set them like this (PowerShell / bash):

```powershell
$env:QI_RAW_ROOT = "C:\path\to\SMQ BIBLES"
```

```bash
export QI_RAW_ROOT="$HOME/SMQ BIBLES"
```

Never commit keys: `.env` files are git-ignored.

## Building the corpus (pipeline)

Run from the repository root, in this order (each step's inputs and outputs
are what the scripts read and write; later steps need earlier outputs):

| Step | Command | Writes |
|---|---|---|
| 1 | `python -m src.ingestion.inventory` | `data/raw_inventory.csv` |
| 2 | `python -m src.ingestion.archive_inventory` | `data/archive_inventory.csv` |
| 3 | `python -m src.ingestion.unified_inventory` | `data/unified_corpus.csv`, `data/cross_source_duplicates.csv` |
| 4 | `python -m src.ingestion.batch_extract_docx` | `data/processed/documents/*.json` (`.docx` files) |
| 4b | `python -m src.ingestion.extract_legacy` | more `data/processed/documents/*.json` from `.doc` and `.pdf` files, plus `legacy_extraction_report.csv` |
| 5 | `python -m src.parsing.segment_v2 --all` | `data/processed/question_records_v2.jsonl` |
| 6 | `python -m src.processing.deduplicate_questions` | `data/processed/question_records_v3.jsonl` (+ duplicate and answer-conflict reports) |
| 7 | `python -m src.processing.repair_metadata` | `question_records_v3_resolved.jsonl`, `metadata_repair_report.json`, `metadata_review.csv` (v3 itself is never modified) |

Optional reports: `src.ingestion.deduplicate`, `src.ingestion.analyze_inventory`,
`src.ingestion.corpus_report`.

**Steps 5 and 6 overwrite their outputs.** Back up first:

```bash
python -m src.tools.backup_data            # copies data/ to backups/data-<UTC stamp>/ with a SHA-256 manifest
python -m src.tools.backup_data --verify backups/data-20260101T000000Z
```

`backups/` is git-ignored. Every question record keeps its provenance
(source documents, blocks and metadata variants), so please keep it.

### Metadata: evidence or unknown

Step 7 re-derives each question's year **per appearance** (a question that was asked in
several seasons keeps every season) from agreeing evidence in the file path and in the
document's title/header lines. Missing, ambiguous or conflicting evidence leaves the
year *unknown* and lists the document in `metadata_review.csv`. To settle one yourself,
add a row to `data/metadata_overrides.csv` (`document_id,year,subject`) and re-run.

### Measuring corpus quality

A true error rate needs a person to judge a random sample, so the audit has three steps:

```bash
python -m src.tools.audit_corpus checks          # automatic suspect-rates over the WHOLE corpus
python -m src.tools.audit_corpus sample --n 200  # writes data/processed/audit/audit_sample.csv
# open the CSV (Excel / LibreOffice / Sheets), compare each question with the source_excerpt,
# and fill seg_ok, answer_ok, subject_ok, year_ok, type_ok with y / n / na
python -m src.tools.audit_corpus report          # error rates with 95% confidence intervals
```

The sample is random but reproducible (`--seed`), stratified by subject and question type,
and an existing sample is never overwritten without `--force`.

### Topics (taxonomy)

`data/taxonomy/nsmq_taxonomy.draft.json` is a **draft for you to approve**: the 44 topics the
app already uses (unchanged) plus 19 topics marked `"proposed": true`, which come from
general knowledge of Senior High School science and maths and have **not** been checked against
the official syllabus or your corpus. Edit it (rename, remove, fix keywords) and set `status`
to `approved`.

```bash
python -m src.analysis.classify_topics        # writes question_topics.jsonl + a report
```

Each question gets a topic and *how* it was assigned: `seed` (you labelled it in
`data/taxonomy/seeds.csv`, columns `question_id,topic`), `weak` (one topic has a single clear
keyword winner), `classifier` (a local TF-IDF model, only when it is clearly ahead) or
`unknown` (never guessed). The report shows counts per method and a cross-validated
accuracy, which measures agreement with the keyword rules, not real correctness: label a
sample in `seeds.csv` to measure that.

### Topic priorities and the forecast

```bash
python -m src.db.corpus_db            # the corpus database (after the pipeline and topic labelling)
python -m src.analytics.priorities    # data/processed/analytics/topic_priorities.json + a printed summary
streamlit run app.py                  # then open "Topic priorities" in the sidebar
python -m src.analytics.narrative     # optional AI study notes: shows the cost, spends nothing (add --yes)
```

**What it does.** For each subject it measures how much of each season's labelled questions were on
each topic, then forecasts the share for the next season: a recency-weighted average (half-life 3
seasons) with an 80% range taken from how much the share has actually moved between seasons. It
also reports how often a *paper* contained the topic, the trend, and the real past questions behind
the top topics. Everything is computed locally; the model only writes the optional study notes.

**How far to trust it.** The report always runs a **backtest**: each past season is forecast using
only earlier seasons and compared with what happened, against two naive rules ("same as last
season", "long-run average"). The verdict is written from those numbers and says plainly when the
forecast does *not* beat them. A half-life table shows how much the weighting matters. Only the
high-precision labels (`seed`, `weak`) are used unless you pass `--include-classifier`, and a
subject with fewer than 3 seasons is listed but not forecast.

**What it is not.** With roughly a dozen seasons the ranges are wide, topic names come from a draft
taxonomy until you approve it, and it is a forecast of *how much of a paper each topic tends to
take*, never a prediction of exact questions. The AI study notes see only the computed statistics;
any note containing a number that is not in them is withheld.

### Using Claude without overspending

All model calls go through `src/llm`. Before **every** call the budget guard checks the
worst-case cost against the caps in `data/llm_budget.json` (a total cap for the whole $25
credit and one cap per purpose) and refuses the call if it could pass one. Every call, its
tokens and its cost are logged in the state database, and identical requests are answered
from a cache for free.

```bash
python -m src.llm.status              # where does the credit stand?   (--json for scripts)
export QI_LLM_DISABLED=1              # emergency off switch for every model call
```

Check the whole integration end to end on **your own machine** (a cloud session cannot hold a Claude API key):

```bash
python -m src.llm.smoke_test          # shows the worst-case cost and spends nothing
python -m src.llm.smoke_test --yes    # three tiny calls: answer judge, cache hit, generation (well under 1 cent)
```

Raising a cap is the project owner's decision (edit `data/llm_budget.json`); also set the
workspace spend limit in the Anthropic Console to the same total. Prices live in
`src/llm/pricing.py` (dated) and can be overridden in `data/llm_prices.json`.

### Marking answers

Grading is tiered and mostly free: (1) case, punctuation, numbers, units, lists and formulae;
(2) British/American spellings, plurals and one slip in the stem of a long word; (3) only for
*ambiguous* wording, a small model (Haiku) when `QI_LLM_GRADING=1`. Related-but-different terms
(nitrate/nitrite, ethanol/ethanal) are never forgiven for free, and without the AI marker an
ambiguous answer is simply marked wrong. To measure it on your own answers:

```bash
python -m src.tools.grading_eval --cases my_labelled_answers.csv                  # free tiers only
python -m src.tools.grading_eval --cases my_labelled_answers.csv --use-llm        # shows the worst-case cost
python -m src.tools.grading_eval --cases my_labelled_answers.csv --use-llm --yes --max-cost 0.25
```

The CSV needs the columns `expected, student, human` (`y`/`n`; optional `question`, `variants`).
`data/grading_eval/example_cases.csv` shows the format. The target is >= 95% agreement on 200
answers; the tool reports accuracy with a confidence interval and lists false accepts (the
harmful error) separately.

### Databases

The JSONL files stay the source of truth. Two SQLite databases (both git-ignored) sit beside them:

| Database | Path | Rebuildable? | Holds |
|---|---|---|---|
| corpus | `data/processed/corpus.sqlite` | **yes, derived** | questions, every *appearance* of a question (year, source document and blocks), answer variants, topic labels, the taxonomy, and a `topic_year_counts` view for trend analysis |
| state | `data/state/state.sqlite` (`QI_STATE_DB`) | **no** | the LLM usage log (calls, tokens, cost) now; students and their attempts later |

```bash
python -m src.db.corpus_db        # rebuild corpus.sqlite from the JSONL files (atomic; a failed build keeps the old file)
python -m src.tools.backup_data --source data/state --dest backups     # back up the state database
```

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests use only synthetic data and need no API key or network. Tests named
`test_known_*` document behaviour that is wrong on purpose and is awaiting a
decision.

## Layout

```
app.py                      Streamlit app
src/ai/quiz_ai.py           corpus + BM25 retrieval, pattern profile, question generation prompts
src/analytics/              topic series, forecast, backtest, evidence, question style, report, AI notes
pages/                      extra Streamlit pages (Topic priorities)
src/llm/                    the one place the app calls Claude: prices, spend guard, client, answer judge
src/grading.py              local answer grading
src/constants.py            subjects and question types (single source of truth)
src/config.py               paths (environment-overridable)
src/ingestion/              inventory, deduplication, .docx and legacy (.doc/.pdf) extraction
src/parsing/segment_v2.py   question segmentation (current)
src/processing/             question-level deduplication, metadata resolution
src/analysis/               topic taxonomy, local topic classifier and the labelling CLI
data/taxonomy/              the topic taxonomy (draft) and your seed labels
src/db/                     corpus database (derived) and state database (usage log, later students)
src/tools/backup_data.py    verifiable data backup
src/tools/audit_corpus.py   corpus quality checks, review sample and error-rate report
tests/                      pytest suite
```

## Known limitations

* `.doc` files need LibreOffice installed (or `QI_SOFFICE` pointing at `soffice`); PDF
  text is read locally with PyMuPDF. PDF pages that are only images (scans) are
  reported as `needs_ocr` and are **not** read; `.xls` files are not extracted.
* Topic tagging is keyword based (whole-word) and will be replaced by a proper
  taxonomy.
* Answer lines are `Answer`/`Ans` (whole words, any of `: = - .` or a space) or the
  shorthand `A:`/`A=`/`A.` with an explicit separator. A wrapped question line
  such as "A student pushes…" is no longer mistaken for an answer. A corpus built
  before this fix must be regenerated (back up first).
* Grading is local and deterministic (see `src/grading.py`). It ignores case,
  punctuation and layout and compares numbers, known units and lists
  sensibly. In **chemistry** quizzes an expected chemical symbol, formula or ion
  (`Co`, `NaCl`, `H2O`, `SO4 2-`) is marked case-sensitively, so `Co` (cobalt)
  and `CO` (carbon monoxide) differ; unicode sub/superscripts (`H₂O`) and spacing
  are tolerated. Plain words that are also symbols (`No`, `He`, `In`, `As`, `At`,
  `Be`, `Am`, `Re`, `Pa`, `Ho`) and Roman numerals stay case-insensitive. Other
  subjects are unaffected (so `CNS` or `ATP` can be typed in lower case).
* The superseded v1 segmenter and the one-off `inspect_*` scripts were removed in
  Phase 0 (they remain in git history, tag `checkpoint/pre-phase1`).
