"""The companies one can bring a key for: is the key good, and which models does it open?

A key goes into one header of one call to its own company. What a company answers is never passed on word for word,
because some of them repeat a part of the key in it.
"""
import http.client
import json
import re
import urllib.error
from urllib.parse import urlsplit
import urllib.request

from . import VERSION, bedrock

SECONDS = 20
SMALL = ("haiku", "nano", "lite", "mini", "luna", "flash")      # how companies call the small and cheap ones
MOST_MODELS = 60                # they travel to the page with every change
KEY, LONG = re.compile(r"[!-~]{8,500}"), re.compile(r"[!-~]{8,4000}")  # a short-term one of Amazon has about 1700
# Models that make pictures, listen or only sort things can't play a person.
NOT_PEOPLE = re.compile(
    r"image|audio|tts|transcrib|speech|realtime|live|embed|moderation|search|instruct|codex|"
    r"whisper|sora|dall|veo|lyria|"
    r"banana|omni|robotics|computer|guard|babbage|davinci|aqa|imagen|translate|cyber",
    re.I,
)


class Trouble(Exception):
    """str() can be shown. bad_key: the company knows for sure that this key is no good. no_list: the key may be good,
    but it may not see the list."""
    def __init__(self, words: str, bad_key: bool = False, no_list: bool = False):
        super().__init__(words)
        self.words, self.bad_key, self.no_list = words, bad_key, no_list


def tidy(key: object, company: dict | None = None, secret: object = None) -> str:
    """What was pasted, without the spaces, quotes and line ends that come along. secret: the second part, which only
    an access key of Amazon has."""
    key, secret = (str(part or "").strip().strip("\"'").strip() for part in (key, secret))
    amazon = (company or {}).get("speaks") == "bedrock"
    if not amazon and key.startswith(bedrock.KINDS):
        raise Trouble("This is a key of AWS. Choose Amazon Bedrock for it.", bad_key=True)
    if not (LONG if amazon else KEY).fullmatch(key):
        raise Trouble(
            "That doesn't look like a key. It is one long word without spaces, copy it once more.", bad_key=True
        )
    if not amazon:
        return key
    try:
        return bedrock.tidy(key, secret)
    except bedrock.Wrong as wrong:
        raise Trouble(str(wrong), bad_key=True) from None


def models(company: dict, key: str) -> list[dict]:
    """[{"id", "name"}] this key may use, the newest first. Raises Trouble."""
    speaks, address, path = company["speaks"], company["address"], "/v1/models"
    if speaks == "anthropic":
        found = _get(company, f"{path}?limit=100", {"x-api-key": key, "anthropic-version": "2023-06-01"}).get("data")
        rows = [(row.get("created_at"), row.get("id"), row.get("display_name")) for row in found or []]
    elif speaks == "gemini":
        found = _get(company, "/v1beta/models?pageSize=1000", {"x-goog-api-key": key}).get("models")
        rows = [("", str(row.get("name", "")).removeprefix("models/"), row.get("displayName")) for row in found or []
                if "generateContent" in (row.get("supportedGenerationMethods") or [])]
        rows = [row for row in reversed(rows) if row[1].startswith("gemini")]
    elif speaks == "bedrock":
        lists, path = company["lists"], "/inference-profiles?maxResults=1000&type=SYSTEM_DEFINED"
        door = bedrock.headers(key, company["region"], "GET", urlsplit(lists).netloc, path)
        found = _get(company | {"address": lists}, path, door).get("inferenceProfileSummaries")
        rows = [(row.get("createdAt"), row.get("inferenceProfileId"), row.get("inferenceProfileName"))
                for row in found or [] if ".anthropic.claude" in str(row.get("inferenceProfileId"))
                and not bedrock.OLD.search(row["inferenceProfileId"])]
        rows = [(when, id, str(name or id).replace("Anthropic ", "")) for when, id, name in rows]
    else:
        if "openrouter.ai" in address:  # its list is open to everybody, so it proves nothing about the key
            _get(company, "/v1/key", {"authorization": f"Bearer {key}"})
        found = _get(company, path, {"authorization": f"Bearer {key}"}).get("data")
        rows = [(row.get("created"), row.get("id"), row.get("name")) for row in found or []]
    rows = [
        (str(when or ""), str(id), str(name or id)) for when, id, name in rows if id and not NOT_PEOPLE.search(str(id))
    ]
    rows.sort(key=lambda row: row[0], reverse=True)
    chosen = suggested(company, [row[1] for row in rows])
    first = [row for row in rows if row[1] == chosen]
    return [
        {"id": id[:120], "name": name[:80]}
        for _, id, name in (first + [row for row in rows if row[1] != chosen])[:MOST_MODELS]
    ]


def suggested(company: dict, ids: list[str]) -> str | None:
    """The one to begin with, from a list with the newest first. The names in models.yaml get old, so when that one is
    gone, it's the newest whose name says that it is small."""
    if company.get("suggested") in ids or not ids:
        return company.get("suggested")
    return next((id for word in SMALL for id in ids if word in re.split(r"[^a-z]+", id.lower())), ids[0])


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):                  # a key never follows to another address
        return None


def _get(company: dict, path: str, headers: dict) -> dict:
    name = company["name"]
    ask = urllib.request.Request(
        company["address"] + path,
        headers={"user-agent": f"augura-agent-worlds/{VERSION}", "accept": "application/json"},
    )
    for header, value in headers.items():
        ask.add_unredirected_header(header, value)
    try:
        with urllib.request.build_opener(_Stay).open(ask, timeout=SECONDS) as reply:
            answer = json.loads(reply.read(8 << 20))
            return answer if isinstance(answer, dict) else {}
    except urllib.error.HTTPError as error:
        status = error.code
        said = ""
        if status in (400, 403):                        # Google says 400 to a wrong key
            try:
                said = error.read(4000).decode("utf-8", "replace").lower()
            except (OSError, http.client.HTTPException):    # it broke off, and the number alone has to do
                pass
        error.close()
        if company["speaks"] == "bedrock" and status in (400, 403):
            if known := bedrock.trouble(said):
                raise Trouble(*known) from None
            raise Trouble(
                f"{name} doesn't let this key see the list of models. Allow it bedrock:ListInferenceProfiles in AWS, "
                "or go on with the model that is chosen here.", no_list=True
            ) from None
        if status in (401, 403) or "api key not valid" in said or "api_key_invalid" in said:
            raise Trouble(
                f"{name} says that this key isn't valid. Copy it once more, or make a new one.", bad_key=True
            ) from None
        if status == 402:
            raise Trouble(f"{name} says that there is no money left on this account.") from None
        if status == 429:
            raise Trouble(
                f"{name} says that this key is asked too often right now, or has nothing left. Try again in a minute."
            ) from None
        raise Trouble(f"{name} has trouble of its own right now (it answered {status}). Try again later.") from None
    except (OSError, ValueError):
        raise Trouble(f"{name} can't be reached. Is the internet there?") from None
