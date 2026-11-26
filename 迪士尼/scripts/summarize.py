"""Generate the four module summaries from prepared Hong Kong Disneyland CSVs."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from statistics import mean


ROOT = Path(__file__).resolve().parents[1]
SENTIMENT_POINTS = {"正面": 100, "中性": 60, "负面": 20}
DRIVER_FIELDS = ("previsit_pull_drivers", "previsit_frictions", "previsit_upgrades")


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def average(rows, field):
    values = [int(row[field]) for row in rows]
    return round(mean(values), 4) if values else None


def ratio(count, total):
    return round(count / total, 6) if total else None


def sentiment_distribution(rows):
    counts = Counter(row["sentiment"] for row in rows)
    return {
        "count": len(rows),
        "sentiment_counts": {name: counts[name] for name in SENTIMENT_POINTS},
        "sentiment_shares": {name: ratio(counts[name], len(rows)) for name in SENTIMENT_POINTS},
        "score_100": (
            round(sum(SENTIMENT_POINTS[row["sentiment"]] for row in rows) / len(rows), 1)
            if rows else None
        ),
    }


def matches(row, field, label):
    return label in row[field].split("|")


def labels(keywords, field):
    return list(dict.fromkeys(row["label"] for row in keywords if row["field"] == field))


def summarize(posts, comments, keywords):
    personas = []
    for label in labels(keywords, "primary_persona"):
        rows = [row for row in posts if row["primary_persona"] == label]
        cross_border = sum(row["is_cross_border"] == "1" for row in rows)
        days = Counter(row["day_type"] for row in rows)
        personas.append({
            "label": label, "post_count": len(rows),
            "post_share": ratio(len(rows), len(posts)),
            "cross_border_hint_count": cross_border,
            "cross_border_hint_share": ratio(cross_border, len(rows)),
            "posts_by_day_type": dict(days),
        })

    drivers = []
    for field in DRIVER_FIELDS:
        for label in labels(keywords, field):
            post_rows = [row for row in posts if matches(row, field, label)]
            comment_rows = [row for row in comments if matches(row, field, label)]
            drivers.append({
                "field": field, "label": label,
                "post_count": len(post_rows),
                "post_mention_share": ratio(len(post_rows), len(posts)),
                "average_post_collections": average(post_rows, "collected_num"),
                "comment_count": len(comment_rows),
            })
    questions = Counter(row["consultation_topic"] for row in comments if row["consultation_topic"])
    total_questions = sum(questions.values())

    experiences = []
    for label in labels(keywords, "inpark_aspects"):
        post_rows = [row for row in posts if matches(row, "inpark_aspects", label)]
        comment_rows = [row for row in comments if matches(row, "inpark_aspects", label)]
        expectation = sentiment_distribution(post_rows)
        feedback = sentiment_distribution(comment_rows)
        expected_score, feedback_score = expectation["score_100"], feedback["score_100"]
        negative = [row for row in comment_rows if row["sentiment"] == "负面"]
        experiences.append({
            "label": label, "posts": expectation, "comments": feedback,
            "score_drop": (
                round(expected_score - feedback_score, 1)
                if expected_score is not None and feedback_score is not None else None
            ),
            "negative_comment_count": len(negative),
            "negative_comment_likes": sum(int(row["like_num"]) for row in negative),
        })

    posts_by_id = {row["note_id"]: row for row in posts}
    calendar_comments = Counter(
        posts_by_id[row["note_id"]]["calendar_day_type"] for row in comments
    )
    calendar = []
    for label in dict.fromkeys(row["calendar_day_type"] for row in posts):
        rows = [row for row in posts if row["calendar_day_type"] == label]
        calendar.append({
            "label": label, "post_count": len(rows),
            "post_share": ratio(len(rows), len(posts)),
            "linked_comment_count": calendar_comments[label],
            "average_post_interactions": average(rows, "interaction_total"),
        })

    return {
        "park": posts[0]["park"],
        "post_count": len(posts), "comment_count": len(comments),
        "post_date_range": [min(row["publish_date"] for row in posts), max(row["publish_date"] for row in posts)],
        "comment_date_range": [min(row["comment_date"] for row in comments), max(row["comment_date"] for row in comments)],
        "comment_before_post_count": sum(row["comment_before_post_flag"] == "1" for row in comments),
        "module_1_personas": personas,
        "module_2_previsit": {
            "drivers": drivers,
            "question_count": total_questions,
            "question_share": ratio(total_questions, len(comments)),
            "question_topics": [
                {"label": label, "count": count, "share_of_questions": ratio(count, total_questions)}
                for label, count in questions.most_common()
            ],
        },
        "module_3_experience": experiences,
        "module_4_calendar": {
            "day_types": calendar,
            "posts_by_publish_month": dict(sorted(Counter(row["publish_month"] for row in posts).items())),
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "hkdl_summary.json")
    args = parser.parse_args()
    posts = read_csv(ROOT / "data" / "hkdl_posts.csv")
    comments = read_csv(ROOT / "data" / "hkdl_comments.csv")
    keywords = read_csv(ROOT / "config" / "hkdl_keywords.csv")
    report = summarize(posts, comments, keywords)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

