"""The replies to the required questions of a KM, for the document a template
renders from them."""

import re
import uuid
from typing import Any

import pytest

# The values tried, in this order, for a value question with patterns.
CANDIDATES = (
    "eng",
    "ES",
    "EUR",
    "2026-01-01",
    "0000-0002-1825-0097",
    "10.1234/madmp",
    "https://example.org/madmp",
    "1",
)

# A value of each DSW value type, for a value question without patterns. A
# string one is written as "madmp <rules path>".
TYPED = {
    "EmailQuestionValueType": "data.centre@example.org",
    "UrlQuestionValueType": "https://example.org/madmp",
    "DateQuestionValueType": "2026-01-01",
    "DateTimeQuestionValueType": "2026-01-01T00:00:00Z",
    "NumberQuestionValueType": "1",
}


class Replies:
    """The replies to every required question of a KM, as DSW holds them: a
    path of entity uuids joined with dots, and its value, a string, or the
    uuids of the items or the choices.

    Each required question gets a reply of its kind: the first answer of an
    options question, the first choice of a multi-choice one, one item of a
    list, then a value of its type for a value question, the first of
    ``CANDIDATES`` its patterns accept when it has some, ``title`` for the
    title.
    """

    def __init__(self, events: list[dict[str, Any]], title: str):
        self.children: dict[str, list[dict[str, Any]]] = {}
        for event in events:
            self.children.setdefault(event["parentUuid"], []).append(event)
        self.title = title
        self.replies: dict[str, Any] = {}
        root = next(
            e["entityUuid"]
            for e in events
            if e["content"]["eventType"] == "AddKnowledgeModelEvent"
        )
        for chapter in self.entities(root, "AddChapterEvent"):
            for question in self.children.get(chapter["entityUuid"], []):
                self.reply(question, chapter["entityUuid"])

    def entities(self, parent: str, event_type: str) -> list[dict[str, Any]]:
        return [
            e
            for e in self.children.get(parent, [])
            if e["content"]["eventType"] == event_type
        ]

    def value(self, question: dict[str, Any]) -> str:
        """A value the question takes."""
        content = question["content"]
        annotations = content.get("annotations") or []
        path = annotations[0]["value"] if annotations else ""
        if path == "title":
            return self.title
        patterns = [
            v["value"]
            for v in content.get("validations") or []
            if v["type"] == "RegexQuestionValidation"
        ]
        if patterns:
            for candidate in CANDIDATES:
                if all(re.fullmatch(p, candidate) for p in patterns):
                    return candidate
            pytest.fail(f"{path}: no value of CANDIDATES matches {patterns}")
        return TYPED.get(content.get("valueType"), f"madmp {path}")

    def reply(self, question: dict[str, Any], prefix: str) -> None:
        """Reply to a required question under ``prefix``, then to the
        required questions its reply opens."""
        content = question["content"]
        if not content.get("requiredPhaseUuid"):
            return
        entity = question["entityUuid"]
        path = f"{prefix}.{entity}"
        kind = content["questionType"]
        if kind == "ValueQuestion":
            self.replies[path] = self.value(question)
        elif kind == "OptionsQuestion":
            answer = next(
                a
                for a in self.entities(entity, "AddAnswerEvent")
                if a["content"]["label"] != "Other"
            )
            self.replies[path] = answer["entityUuid"]
            for child in self.children.get(answer["entityUuid"], []):
                self.reply(child, f"{path}.{answer['entityUuid']}")
        elif kind == "MultiChoiceQuestion":
            choice = self.entities(entity, "AddChoiceEvent")[0]
            self.replies[path] = [choice["entityUuid"]]
        elif kind == "ListQuestion":
            item = str(uuid.uuid4())
            self.replies[path] = [item]
            children = self.children.get(entity, [])
            # A list of one value: its only question, not required itself.
            if len(children) == 1 and not children[0]["content"].get(
                "requiredPhaseUuid"
            ):
                self.replies[f"{path}.{item}.{children[0]['entityUuid']}"] = self.value(
                    children[0]
                )
            for child in children:
                self.reply(child, f"{path}.{item}")
