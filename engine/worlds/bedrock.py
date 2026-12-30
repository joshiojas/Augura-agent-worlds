"""Amazon Bedrock: where it stands, which keys open it, and what its no means.

Two kinds of keys open it. A Bedrock API key goes along as it is. An access key has two parts, kept as "AKIA...:secret",
and the secret never leaves this computer: every question is signed with it, the way AWS wants it (Signature Version 4).
"""

import base64
import binascii
import hashlib
import hmac
import re
import time

KINDS = ("AKIA", "ASIA", "ABSK", "bedrock-api-key-")             # how a key of AWS begins
PAIR = re.compile(r"(AKIA[A-Z0-9]{12,124}):([A-Za-z0-9/+=]{30,128})")
HOME = re.compile(rb"X-Amz-Credential=[^&]*?%2F\d{8}%2F([a-z0-9-]+)%2F")
# These are still on Amazon's list, but there they only know an older way to be asked than ours.
OLD = re.compile(r"claude-(?:3|instant|v2|sonnet-4|opus-4(?!-[78]))")

# What Amazon says, and what it means: (signs of it, words for the watcher, is it the key?). The first one counts.
NOES = (
    (
        ("signature expired", "signature not yet current"),
        "Amazon says that the clock of this computer is wrong. Set it right, start Docker again, and try once more.",
        False,
    ),
    (
        ("token has expired", "token included in the request is expired"),
        "This key for Amazon Bedrock has run out. A short-term one lasts twelve hours at the most. Put in a new one, "
        "best a long-term one.",
        True,
    ),
    (                                       # the same words for a wrong key and for a region that is switched off
        ("token included in the request is invalid",),
        "Amazon Bedrock doesn't take this key in this region. Copy both parts once more. If they are right, the region "
        "isn't switched on in your AWS account: choose US East (N. Virginia), which always is.",
        True,
    ),
    (
        ("api key is valid", "api key format", "in the api key", "signature we calculated"),
        "Amazon Bedrock doesn't take this key. Copy it once more, or make a new one.",
        True,
    ),
    (
        ("use case",),
        "Amazon wants to know once what you use Claude for. Choose a Claude model in the model catalog of the Bedrock "
        "console, fill in the short form there, and try again some minutes later.",
        False,
    ),
    (
        ("payment_instrument", "payment instrument"),
        "Amazon has no valid way to be paid for this AWS account. Put that right in the AWS console, and try again.",
        False,
    ),
    (
        ("aws-marketplace:",),
        "This key may not switch on Claude in your AWS account. Give its user the AWS policy "
        "AmazonBedrockLimitedAccess, and try again some minutes later.",
        False,
    ),
)


class Wrong(Exception):
    """What was pasted can't be a key. str() can be shown."""


def tidy(key: str, secret: str = "") -> str:
    """One text for both kinds of keys. `key` and `secret` come without spaces and quotes around them."""
    if key.startswith("ASIA"):
        raise Wrong(
            "An access key that begins with ASIA only works for some hours and has a third part. Take one that begins "
            "with AKIA, or a Bedrock API key."
        )
    if key.startswith(("ABSK", "bedrock-api-key-")):
        return key
    if not key.startswith("AKIA"):          # it could be a secret alone, and that one must not go anywhere
        raise Wrong(
            "That isn't a key for Amazon Bedrock. An API key begins with ABSK or bedrock-api-key-. An access key ID "
            "begins with AKIA, and its secret comes after it, in a field of its own."
        )
    whole = key if ":" in key else f"{key}:{secret}"
    if whole.endswith(":"):
        raise Wrong("An access key has two parts. Put in the secret access key as well.")
    if not PAIR.fullmatch(whole):
        raise Wrong("That doesn't look like an access key ID and its secret. Copy both once more.")
    return whole


def region_of(key: str) -> str | None:
    """A short-term key only opens the region it was made in, and carries its name inside."""
    if not key.startswith("bedrock-api-key-"):
        return None
    inside = key.removeprefix("bedrock-api-key-")
    try:
        found = HOME.search(base64.b64decode(inside + "=" * (-len(inside) % 4)))
    except (binascii.Error, ValueError):
        return None
    return found[1].decode() if found else None


def at(company: dict, region: str | None) -> dict:
    """The same company in one of its regions, if it has some. Only a region of our own list gets into the address,
    because the key goes there."""
    regions = company.get("regions")
    if not regions:
        return company
    region = region if region in regions else next(iter(regions))
    places = {name: company[name].format(region=region) for name in ("address", "lists")}
    return company | places | {"region": region}


def headers(key: str, region: str, method: str, host: str, path: str, data=b"", now: float | None = None) -> dict:
    """What opens the door for this one call. path: with everything behind the question mark, sorted by name."""
    pair = PAIR.fullmatch(key)
    if not pair:
        return {"authorization": f"Bearer {key}"}
    when = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(now))
    place, _, more = path.partition("?")
    signed = f"host:{host}\nx-amz-date:{when}\n\nhost;x-amz-date"
    call = f"{method}\n{place}\n{more}\n{signed}\n{hashlib.sha256(data).hexdigest()}"
    scope = f"{when[:8]}/{region}/bedrock/aws4_request"
    words = f"AWS4-HMAC-SHA256\n{when}\n{scope}\n{hashlib.sha256(call.encode()).hexdigest()}"
    sign = f"AWS4{pair[2]}".encode()
    for part in (*scope.split("/"), words):
        sign = hmac.digest(sign, part.encode(), "sha256")
    return {
        "x-amz-date": when,
        "authorization": f"AWS4-HMAC-SHA256 Credential={pair[1]}/{scope}, SignedHeaders=host;x-amz-date, "
        f"Signature={sign.hex()}",
    }


def trouble(said: str) -> tuple[str, bool] | None:
    """(a sentence, is it the key?) for a no of Amazon, or None when it's nothing special."""
    said = said.lower()
    return next(((words, bad) for signs, words, bad in NOES if any(sign in said for sign in signs)), None)
