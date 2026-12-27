"""Per-subject, per-season topic series.

For each subject the "seasons" are the years with at least one usable
observation. A topic's series is defined over ALL of the subject's seasons
(zero when it did not appear), so shares across topics sum to 1 in every season.

* share      topic questions / all labelled questions that season. This is the
             normalisation that makes seasons of different sizes comparable.
* paper rate the fraction of that season's papers (source documents) that had at
             least one question on the topic: roughly "how likely is a given paper
             to contain this topic".
"""

from collections import defaultdict
from dataclasses import dataclass, field


@dataclass
class TopicSeries:
    counts: dict = field(default_factory=dict)
    paper_counts: dict = field(default_factory=dict)


@dataclass
class SubjectSeries:
    subject: str
    years: list = field(default_factory=list)
    totals: dict = field(default_factory=dict)
    papers: dict = field(default_factory=dict)
    topics: dict = field(default_factory=dict)

    def shares(self, topic):
        counts = self.topics[topic].counts

        return {year: counts[year] / self.totals[year] for year in self.years}

    def paper_rates(self, topic):
        paper_counts = self.topics[topic].paper_counts

        return {year: paper_counts[year] / self.papers[year] for year in self.years}


def build_series(rows):
    """``{subject: SubjectSeries}`` from a list of ``Observation``."""

    counts = defaultdict(lambda: defaultdict(int))          # subject -> (topic, year) -> n
    documents = defaultdict(lambda: defaultdict(set))       # subject -> (topic, year) -> {document}
    totals = defaultdict(lambda: defaultdict(int))          # subject -> year -> n
    season_documents = defaultdict(lambda: defaultdict(set))  # subject -> year -> {document}

    for row in rows:
        counts[row.subject][(row.topic, row.year)] += 1
        documents[row.subject][(row.topic, row.year)].add(row.document_id)
        totals[row.subject][row.year] += 1
        season_documents[row.subject][row.year].add(row.document_id)

    result = {}

    for subject in sorted(counts):
        years = sorted(totals[subject])
        topic_names = sorted({topic for topic, _ in counts[subject]})

        result[subject] = SubjectSeries(
            subject=subject,
            years=years,
            totals=dict(totals[subject]),
            papers={year: len(season_documents[subject][year]) for year in years},
            topics={
                topic: TopicSeries(
                    counts={year: counts[subject].get((topic, year), 0) for year in years},
                    paper_counts={year: len(documents[subject].get((topic, year), ())) for year in years},
                )
                for topic in topic_names
            },
        )

    return result
