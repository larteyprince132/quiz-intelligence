"""Topic priorities: what past NSMQ papers suggest about the next season.

Reads the report built by ``python -m src.analytics.priorities``; makes no model
call. Every figure can be traced to real past questions, and the page leads with
how well the method has actually done when tested on past seasons.
"""

import json
from pathlib import Path

import streamlit as st

from src.analytics import priorities

st.set_page_config(
    page_title="Topic priorities",
    page_icon="📊",
    layout="wide",
)

st.title("📊 Topic priorities")

st.caption(
    "What past NSMQ papers suggest about how much of a paper each topic tends to take. "
    "These are statistics about topics, never a prediction of exact questions."
)


@st.cache_data
def load_report(path, modified, size):
    return json.loads(Path(path).read_text(encoding="utf-8"))


path = priorities.OUTPUT_DIR / priorities.REPORT_NAME

if not path.exists():

    st.info(
        "No topic-priority report has been built yet. Build it with "
        "`python -m src.db.corpus_db` and then `python -m src.analytics.priorities`."
    )

    st.stop()


stat = path.stat()

report = load_report(str(path), stat.st_mtime_ns, stat.st_size)


# ---------------------------------------------------------------- trust first

st.subheader("How far can you trust this?")

st.info(report["backtest"]["verdict"])

with st.expander("What this can and cannot tell you"):

    for limit in report["limits"]:

        st.markdown(f"- {limit}")

    quality = report["data_quality"]

    st.markdown(
        f"- Built from {quality['used']} usable question appearances "
        f"out of {quality['appearances_total']}."
    )


sensitivity = report["backtest"].get("half_life_sensitivity") or []

if report["backtest"]["overall"] and sensitivity:

    with st.expander("How the forecast was tested"):

        st.markdown(
            "Each past season was forecast using only the seasons before it. "
            "Weighting recent seasons more (a shorter half-life) follows changes in "
            "the topics faster:"
        )

        for row in sensitivity:

            st.markdown(
                f"- half-life of {row['half_life']:g} season(s): average error "
                f"{row['mae'] * 100:.1f} points of a season's questions; the 80% range "
                f"held the real share {row['interval_coverage']:.0%} of the time"
            )


# -------------------------------------------------------------------- subject

subjects = sorted(report["subjects"])

if not subjects:

    st.warning("There is no usable data yet.")

    st.stop()

subject = st.selectbox("Subject", subjects)

entry = report["subjects"][subject]

seasons = entry["seasons"]


def describe_style(styles):

    lines = []

    for kind, profile in styles.items():

        opening = ", ".join(word for word, _ in profile["top_first_words"][:3])

        lines.append(
            f"**{kind}** ({profile['questions']} questions): questions are typically "
            f"{profile['question_words']['median']:.0f} words "
            f"(middle half {profile['question_words']['p25']:.0f}-{profile['question_words']['p75']:.0f}); "
            f"{profile['share_single_word_answer']:.0%} of answers are a single word and "
            f"{profile['share_numeric_answer']:.0%} start with a number; "
            f"a worked solution is given for {profile['share_with_solution']:.0%}. "
            f"They often start with: {opening}."
        )

    return lines


if not entry["forecastable"]:

    st.warning(
        f"Not enough seasons of {subject} data to forecast "
        f"({len(seasons)} so far: {', '.join(str(y) for y in seasons)}; at least "
        f"{report['settings']['min_seasons']} are needed)."
    )

    if entry["style"]:

        with st.expander("How these questions are usually phrased"):

            for line in describe_style(entry["style"]):

                st.markdown(line)

    st.stop()


st.subheader(f"{subject.title()}: what to expect in {entry['target_year']}")

st.caption(
    f"Based on {len(seasons)} seasons ({seasons[0]}-{seasons[-1]}) and "
    f"{entry['labelled_questions']} labelled questions. 'Expected share' is the part of "
    "a season's questions that is likely to be on the topic; the range is an 80% interval."
)

rows = entry["priorities"]

st.dataframe(
    [
        {
            "Topic": row["topic"],
            "Expected share": f"{row['expected_share']:.0%}",
            "Likely range (80%)": f"{row['share_low']:.0%}-{row['share_high']:.0%}",
            "In papers": f"{row['paper_rate']:.0%}",
            "Trend": row["trend"],
            "Seasons seen": f"{row['seasons_present']} of {row['seasons_total']}",
            "Last seen": row["last_seen_year"],
        }
        for row in rows
    ],
    hide_index=True,
    width="stretch",
)

st.bar_chart(
    [
        {"Topic": row["topic"], "Expected share (%)": round(row["expected_share"] * 100, 1)}
        for row in rows[:12]
    ],
    x="Topic",
    y="Expected share (%)",
)


# ------------------------------------------------------------- AI study notes

note = (report.get("narrative") or {}).get(subject)

if note:

    st.subheader("Study notes")

    if "error" in note:

        st.caption(f"An AI summary is not available ({note['error']}).")

    elif note["withheld"]:

        st.warning(
            "The AI summary for this subject was withheld because it contained numbers "
            "that are not in the statistics above."
        )

    else:

        st.write(note["summary"])

        for advice in note["study_advice"]:

            st.markdown(f"- {advice}")

        st.caption(
            "Written by an AI from the statistics above, and checked so that every number "
            "comes from them. It can still be wrong: use it as a starting point."
        )


# ------------------------------------------------------------------- evidence

if entry["evidence"]:

    st.subheader("The real questions behind the numbers")

    topic = st.selectbox("See the real past questions for", list(entry["evidence"]))

    for item in entry["evidence"][topic]:

        st.markdown(f"**{item['year']}**: {item['total']} question(s) on this topic")

        for example in item["examples"]:

            st.text(example["question_text"])

            st.caption(
                f"Answer: {example['answer']} - "
                f"{example['document_path'] or example['document_id']}"
            )


# ---------------------------------------------------------------------- style

if entry["style"]:

    with st.expander("How these questions are usually phrased"):

        for line in describe_style(entry["style"]):

            st.markdown(line)
