"""Score the assistant on questions.json, against a portal with the sample data and OIDC off.

python -m evals.assistant.score [portal url] [results file]

Uses the ASSISTANT_* settings for the judge too; JUDGE_MODEL picks another model for it.
Start the portal with a higher ASSISTANT_QUESTIONS_PER_HOUR: the default is too low for repeated runs.
"""

import json
import os
import sys
from pathlib import Path
from typing import Any

import httpx

from app.settings import settings

USERS = {
    "alice": "alice.baker@pharma.com",
    "jane": "jane.researcher@pharma.com",
    "john": "john.scientist@pharma.com",
}
JUDGE = """You grade a help assistant. For each expected fact, decide whether the answer states it,
in any wording. Then decide whether the answer claims anything that contradicts an expected fact.
Reply with JSON only: {"facts": [true or false per fact, in order], "contradiction": true or false,
"reason": "one sentence"}"""


def ask(client: httpx.Client, case: dict[str, Any]) -> dict[str, Any]:
    response = client.post(
        "/api/v2/assistant",
        headers={"X-User": USERS[case["user"]]},
        json={
            "messages": [{"role": "user", "content": case["question"]}],
            "page": case.get("page", "/"),
        },
    )
    if response.is_error:
        return {"answer": "", "links": [], "error": response.text}
    return response.json()


def give_consent(client: httpx.Client, user: str) -> None:
    headers = {"X-User": user}
    status = client.get("/api/v2/assistant", headers=headers).raise_for_status().json()
    client.post(
        "/api/v2/assistant/consent",
        headers=headers,
        json={"recipient": status["recipient"]},
    ).raise_for_status()


def judge(case: dict[str, Any], answer: str) -> dict[str, Any]:
    response = httpx.post(
        f"{settings.ASSISTANT_BASE_URL}/chat/completions",
        headers={"Authorization": f"Bearer {settings.ASSISTANT_API_KEY}"},
        timeout=settings.ASSISTANT_TIMEOUT_SECONDS,
        json={
            "model": os.environ.get("JUDGE_MODEL", settings.ASSISTANT_MODEL),
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": JUDGE},
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "question": case["question"],
                            "expected_facts": case["facts"],
                            "answer": answer,
                        }
                    ),
                },
            ],
        },
    )
    response.raise_for_status()
    return json.loads(response.json()["choices"][0]["message"]["content"])


def grade(case: dict[str, Any], reply: dict[str, Any]) -> dict[str, Any]:
    link_ok = not case["link"] or any(
        case["link"] in link["url"] for link in reply["links"]
    )
    verdict = judge(case, reply["answer"]) if reply["answer"] else {"facts": []}
    passed = (
        link_ok
        and len(verdict["facts"]) == len(case["facts"])
        and all(verdict["facts"])
        and not verdict["contradiction"]
    )
    return {**case, **reply, "link_ok": link_ok, "verdict": verdict, "passed": passed}


def main(portal: str = "http://localhost:5050", out: str = "results.json") -> None:
    cases = json.loads(Path(__file__).with_name("questions.json").read_text())
    results = []
    with httpx.Client(base_url=portal, timeout=300) as client:
        for user in USERS.values():
            give_consent(client, user)
        for case in cases:
            result = grade(case, ask(client, case))
            results.append(result)
            print("PASS" if result["passed"] else "FAIL", case["id"], flush=True)
    Path(out).write_text(json.dumps(results, indent=2, ensure_ascii=False))
    print(f"{sum(r['passed'] for r in results)}/{len(results)} passed, see {out}")


if __name__ == "__main__":
    main(*sys.argv[1:])
