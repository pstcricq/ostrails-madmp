"""What a researcher does on a running stack: their documents rendered by DS
Wizard, downloaded, submitted, then read back from the DMP API."""

import json
import os
import time
import uuid

import httpx2
import pytest

from madmp.definitions import PROJECTS, files, load
from madmp.dsw.admin import DEMO_ACCOUNTS, DEMO_PASSWORD
from madmp.dsw.client import DswClient
from madmp.dsw.publish import published_kms, published_templates
from madmp.model import model_for
from madmp.packages.build import build
from madmp.packages.common import package_id
from tests.replies import Replies
from tests.smoke.conftest import DMP_API, refused

# How DS Wizard holds the reply to each type of question.
REPLY_TYPES = {
    "ValueQuestion": "StringReply",
    "OptionsQuestion": "AnswerReply",
    "MultiChoiceQuestion": "MultiChoiceReply",
    "ListQuestion": "ItemListReply",
}


def read(path: str, token: str | None = None) -> httpx2.Response:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return httpx2.get(f"{DMP_API}/dmp-api/dmps/{path}", headers=headers, timeout=20)


def wait(read_state, running: tuple[str, ...]) -> dict:
    """What ``read_state`` gives once its state is none of ``running``, within
    two minutes."""
    for _ in range(120):
        found = read_state()
        if found["state"] not in running:
            return found
        time.sleep(1)
    pytest.fail(f"still {found['state']} after two minutes")


class Project:
    """A researcher's project on the latest version of the last project of the
    repository."""

    def __init__(self, client: DswClient):
        self.client = client
        definition = load(PROJECTS, files(PROJECTS)[-1])
        packages = build(definition, model_for(definition["rules"]))
        self.events = packages.km["packages"][0]["events"]
        self.format = packages.template["formats"][0]["uuid"]
        names = definition["organizationId"], definition["id"]
        self.key = "-".join((*names, "template"))
        package = package_id(definition)
        self.template = published_templates(client, *names)[package]
        created = client.post(
            "/projects",
            {
                "name": "Smoke test",
                "knowledgeModelPackageUuid": published_kms(client, *names)[package],
                "visibility": "PrivateProjectVisibility",
                "sharing": "RestrictedProjectSharing",
                "questionTagUuids": [],
                "documentTemplateUuid": self.template,
                "formatUuid": self.format,
            },
        )
        self.uuid = created["uuid"]

    def reply(self, title: str) -> None:
        """Reply to every required question, the title with ``title``."""
        types = {
            event["entityUuid"]: event["content"].get("questionType")
            for event in self.events
        }
        events = [
            {
                "uuid": str(uuid.uuid4()),
                "type": "SetReplyEvent",
                "path": path,
                "value": {
                    "type": REPLY_TYPES[types[path.rsplit(".", 1)[-1]]],
                    "value": value,
                },
            }
            for path, value in Replies(self.events, title).replies.items()
        ]
        self.client.put(f"/projects/{self.uuid}/content", {"events": events})

    def submit(self, name: str) -> tuple[dict, dict]:
        """A new document, as its download link gives it, and its submission."""
        document = self.client.post(
            "/documents",
            {
                "name": name,
                "projectUuid": self.uuid,
                "documentTemplateUuid": self.template,
                "formatUuid": self.format,
            },
        )["uuid"]
        rendered = wait(
            lambda: next(
                found
                for found in self.client.list_all(
                    f"/projects/{self.uuid}/documents", "documents"
                )
                if found["uuid"] == document
            ),
            ("QueuedDocumentState", "InProgressDocumentState"),
        )
        assert rendered["state"] == "DoneDocumentState", rendered
        content = json.loads(self.client.download(f"/documents/{document}/download"))

        services = self.client.get(
            f"/documents/{document}/available-submission-services"
        )
        assert [service["id"] for service in services] == ["madmp"]
        submission = self.client.post(
            f"/documents/{document}/submissions", {"serviceId": "madmp"}
        )["uuid"]
        return content, wait(
            lambda: next(
                found
                for found in self.client.get(f"/documents/{document}/submissions")
                if found["uuid"] == submission
            ),
            ("InProgressSubmissionState",),
        )


@pytest.fixture
def project(researcher):
    """A new project of the researcher, deleted at the end."""
    project = Project(researcher)
    yield project
    researcher.delete(f"/projects/{project.uuid}")


def test_the_web_interface_answers():
    url = os.environ["DSW_CLIENT_URL"]
    assert httpx2.get(url, timeout=20, follow_redirects=True).status_code == 200


@pytest.mark.parametrize("email", DEMO_ACCOUNTS)
def test_a_demo_account_is_closed(instance, email):
    assert refused(instance, email, DEMO_PASSWORD)


def test_a_dmp_is_refused_then_stored_version_by_version(project):
    token = os.environ["DMP_API_READ_TOKEN"]

    def versions() -> list[int]:
        answer = read(f"{project.key}/versions", token)
        assert answer.status_code in (200, 404), answer.text
        found = answer.json()["versions"] if answer.status_code == 200 else []
        return [version["version"] for version in found]

    before = versions()
    _, empty = project.submit("Empty")
    assert empty["state"] == "ErrorSubmissionState"
    assert "Status Code: 422" in empty["returnedData"]
    assert versions() == before

    for count, text in enumerate(("Smoke test, first", "Smoke test, second"), 1):
        project.reply(text)
        sent, submission = project.submit(text)
        assert submission["state"] == "DoneSubmissionState", submission
        assert sent["dmp"]["title"] == text
        last = len(before) + count
        assert versions() == [*before, *range(len(before) + 1, last + 1)]

        stored = read(f"{project.key}/versions/{last}", token).json()
        dmp_id = {"identifier": project.key, "type": "other"}
        assert stored["dmp"] == {**sent["dmp"], "dmp_id": dmp_id}
        assert stored["metadata"] == sent["metadata"]
        assert stored["assessment"]["fail"] == []

    assert read(project.key, token).json()["version"] == last
    assert read(project.key).status_code == 401
