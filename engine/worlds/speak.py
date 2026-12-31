"""How each AI wants to be asked, and what its answer looks like.

A question goes in, pieces of an answer come out, and everything that can go wrong becomes a Trouble with a sentence for
the watcher. Nothing here knows about people, OpenClaw or limits.

    Ollama       the one on this computer
    Anthropic, OpenAI, Gemini      a company with a key. OpenRouter speaks like OpenAI, with a few words of its own,
                                   and Amazon Bedrock like Anthropic, with doors of its own
"""

from base64 import b64encode
from collections.abc import Callable, Iterator
from dataclasses import dataclass
import http.client
import json
import re
import socket
import ssl
import time
from urllib.parse import unquote, urlsplit
import urllib.request

from . import VERSION, bedrock, ollama

ANSWER = 1000  # tokens an answer may have. A long one has about 400
PONDER = 3000  # and what an AI that thinks before it writes may use on top
QUIET_SECONDS = 100  # so long a company may say nothing. While it reads a new shape it can be silent for a while
KEEP = "30m"  # an Ollama keeps the model in memory so long after the last question
NARROW = 5  # gigabytes. A local model up to this size chooses badly among many things to do
SMALL, LARGE, LARGEST = 8192, 16384, 32768  # how much an Ollama model has before its eyes, in tokens
SPARE = 2  # gigabytes of old pages an Ollama may keep. By itself it goes up to 8, on top of the model
OLD = 0.15  # what one of them takes for each gigabyte of the model, when nobody has measured it. Rather too much


class Trouble(Exception):
    """No thought this time. The words are for the watcher.

    gone      nobody can think right now, and it may pass by itself
    sign_in   the watcher has to do something in the setup: a key that is refused, no money, a model that isn't there
    limit     today's limit is reached
    busy      too many questions at once
    slow, too_long, refused, fault      only this one thought is lost

    again_at: when it is worth another try, in ms since 1970."""

    def __init__(self, kind: str, words: str, again_at: float | None = None):
        super().__init__(words)
        self.kind, self.words, self.again_at = kind, words, again_at


@dataclass(frozen=True)
class Question:
    system: str
    user: str
    shape: dict | None  # a JSON schema the answer has to follow
    model: str
    key: str | None = None


@dataclass
class Piece:
    """A bit of an answer. Counts are totals so far, end says why it is over: done, too_long, refused or broken."""

    text: str = ""
    tokens_in: int | None = None
    tokens_out: int | None = None
    cost: float | None = None  # in dollars, only from companies that say so themselves
    end: str | None = None


Opened = Callable[[Callable[[], None]], None]  # gets a function that breaks the call off


def ms(seconds: float = 0) -> float:
    return (time.time() + seconds) * 1000


def breaker(line: socket.socket) -> Callable[[], None]:
    """A function that ends this call from another thread, also while it waits for the first word."""

    def end() -> None:
        try:
            line.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    return end


# == The AI on this computer ==


class Ollama:
    """Its own way of asking and not OpenAI's, because only that one takes the size of the page and `keep_alive`.

    An Ollama keeps the last page of everybody who asked in the memory, on top of the model. With a large model that is
    more than the computer has, and nothing in a question switches it off. Only when the model goes, they go too.
    old: model -> gigabytes one of them takes."""

    def __init__(self, address: str, old: dict[str, float] | None = None):
        self.client, self.old = ollama.Ollama(address), old or {}
        self.asked: dict[str, int] = {}  # since the model came into the memory
        self.sees: dict[str, int] = {}  # only ever grows: another size loads the whole model again
        self.sizes: dict[str, float] = {}

    def ask(self, question: Question, opened: Opened) -> Iterator[Piece]:
        body = {
            "model": question.model,
            "stream": True,
            "think": False,
            "keep_alive": KEEP,
            "messages": [{"role": "system", "content": question.system}, {"role": "user", "content": question.user}],
            "options": {"num_ctx": self._size(question), "num_predict": ANSWER},
        }
        if question.shape:
            body["format"] = question.shape
        self.asked[question.model] = self.asked.get(question.model, 0) + 1
        try:
            for line in self.client.lines("/api/chat", body, None, lambda line: opened(breaker(line))):
                if "error" in line:
                    raise ollama.Said(500, str(line["error"]))
                end = None
                if line.get("done"):
                    end = "too_long" if line.get("done_reason") == "length" else "done"
                yield Piece(
                    (line.get("message") or {}).get("content") or "",
                    line.get("prompt_eval_count"),
                    line.get("eval_count"),
                    end=end,
                )
        except ollama.Gone:
            raise Trouble("gone", "Ollama doesn't answer. If it was closed, open it again.") from None
        except ollama.Said as no:
            raise self._trouble(no, question.model) from None

    def size(self, model: str) -> float | None:
        """How large a model is, in gigabytes. None when nobody can say it right now."""
        if model not in self.sizes:
            try:
                there = {one["name"]: one["gb"] for one in self.client.models()}
            except (ollama.Gone, ollama.Said):
                return None
            self.sizes |= {model: gb for name, gb in there.items() if ollama.same(name, model)}
        return self.sizes.get(model)

    def is_small(self, model: str) -> bool:
        """Does it need a short page, with only the few steps that make sense most?"""
        size = self.size(model)
        return size is None or size <= NARROW

    def is_full(self, model: str, people: int) -> bool:
        """Would the next question make the pile of old pages too large? One is always kept: a very large model would
        have to come back for every single question."""
        pages = min(self.asked.get(model, 0), people)
        if pages < 2:
            return False
        each = next((gb for name, gb in self.old.items() if ollama.same(name, model)), None)
        return pages * (each or (self.size(model) or NARROW) * OLD) > SPARE

    def let_go(self, model: str, wait: float = 0) -> None:
        """Gives the memory back at once. With wait it comes back when the model is really gone, or after so many
        seconds: a question that comes earlier would keep it, and all the old pages with it."""
        self.asked.pop(model, None)
        try:
            self.client.ask("POST", "/api/generate", {"model": model, "keep_alive": 0}, seconds=3)
            until = time.monotonic() + wait
            while time.monotonic() < until and self.client.is_loaded(model):
                time.sleep(0.1)
        except (ollama.Gone, ollama.Said):
            pass

    def _size(self, question: Question) -> int:
        tokens = guess(question.system) + guess(question.user) + ANSWER
        fits = next((size for size in (SMALL, LARGE) if tokens <= size), LARGEST)
        self.sees[question.model] = max(fits, self.sees.get(question.model, 0))
        return self.sees[question.model]

    @staticmethod
    def _trouble(no: ollama.Said, model: str) -> Trouble:
        said = no.words.lower()
        if no.status == 404 or "not found" in said:
            return Trouble(
                "sign_in", f"Ollama doesn't have {model} any more. Get it again in the setup, or pick another one."
            )
        if "memory" in said or "terminated" in said or "allocate" in said:
            return Trouble(
                "sign_in",
                f"{model} doesn't fit into the memory that is free now. Close something big, or pick a smaller one.",
            )
        if no.status == 503:
            return Trouble("busy", "Ollama has too much to do right now.", ms(10))
        if no.status == 403:
            return Trouble("sign_in", "Ollama refuses to talk to us. Get the newest one from ollama.com/download.")
        return Trouble("fault", f"Ollama couldn't finish the thought: {no.words[:160]}")


def guess(text: str) -> int:
    """About how many tokens a text has, rather too many. Letters outside of English take more."""
    plain = sum(letter < "\u0250" for letter in text)
    return plain // 3 + (len(text) - plain) + 8


# == The companies ==


class Refused(Exception):
    """A company answered with an error."""

    def __init__(self, status: int, body: dict | str, wait: float | None = None):
        super().__init__(status)
        error = body.get("error") if isinstance(body, dict) else None
        self.status, self.wait = status, wait
        self.error = error if isinstance(error, dict) else {}
        self.said = str(self.error.get("message") or error or body)[:2000]
        self.low = f"{self.said} {json.dumps(self.error)}".lower()


class Company:
    """What all of them have in common. The ways of each are in `path`, `headers`, `body` and `piece`."""

    # What can be left out when a model doesn't know it, and how its company complains about it then.
    extras = (
        ("ponder", ("effort", "thinking", "reasoning")),
        ("shape", ("schema", "response_format", "structured", "output_config", "json")),
    )
    tried = 3

    def __init__(self, company: dict):
        self.name, self.address = company["name"], company["address"].rstrip("/")
        self.without: dict[str, set[str]] = {}  # model: what it doesn't know

    def ask(self, question: Question, opened: Opened) -> Iterator[Piece]:
        """The pieces of one answer. An extra this model doesn't know is left out, now and from then on."""
        without = set(self.without.get(question.model, ()))
        for left in range(self.tried, 0, -1):
            began = False
            try:
                for event in self._events(question, without, opened):
                    began = True
                    yield from self.piece(event)
                return
            except Refused as no:
                extra = None if began or left == 1 else self._unknown(no, without)
                if not extra:
                    raise self.trouble(no, question.model) from None
                without.add(extra)
                if "support" in no.low or extra == "ponder":  # it is the model, and not this one shape
                    self.without[question.model] = set(without)

    def _unknown(self, no: Refused, without: set[str]) -> str | None:
        """Which extra this error is about."""
        if no.status not in (400, 404, 422) and "schema_compilation" not in no.low:
            return None
        return next(
            (extra for extra, words in self.extras if extra not in without and any(word in no.low for word in words)),
            None,
        )

    def door(self, question: Question, path: str, data: bytes) -> dict:
        """The headers with the key. Only Amazon wants to know for which call exactly."""
        return self.headers(question)

    def _events(self, question: Question, without: set[str], opened: Opened) -> Iterator[dict]:
        link, path = reach(self.address)
        path += self.path(question)
        data = json.dumps(self.body(question, without), ensure_ascii=False).encode()
        try:
            link.connect()
            opened(breaker(link.sock))
            link.request(
                "POST",
                path,
                data,
                {
                    "content-type": "application/json",
                    "accept": "text/event-stream",
                    "user-agent": f"augura-agent-worlds/{VERSION}",
                    **self.door(question, path, data),
                },
            )
            reply = link.getresponse()
            if reply.status != 200:
                raise Refused(reply.status, _read(reply), _wait(reply))
            while line := reply.readline(4 << 20):
                if line.startswith(b"data:") and (text := line[5:].strip()) and text != b"[DONE]":
                    event = json.loads(text)
                    if isinstance(event, dict):
                        if error := event.get("error"):
                            raise Refused(_status(error), event)
                        yield event
        except TimeoutError:
            raise Trouble("slow", f"{self.name} didn't answer in time.") from None
        except (OSError, http.client.HTTPException, ValueError, AttributeError) as error:
            if isinstance(error, ssl.SSLCertVerificationError):
                raise Trouble(
                    "gone", f"The line to {self.name} isn't safe: something in between shows a certificate of its own."
                ) from None
            raise Trouble("gone", f"{self.name} can't be reached. Is the internet there?") from None
        finally:
            link.close()

    def trouble(self, no: Refused, model: str) -> Trouble:
        """The company's no in words for the watcher, never in its own words: some of them repeat the key."""
        name, low = self.name, no.low
        if (
            any(
                word in low
                for word in (
                    "credit balance",
                    "credit_balance",
                    "insufficient_quota",
                    "insufficient credits",
                    "spend_limit",
                    "spend limit",
                    "usage_limit_exceeded",
                    "billing",
                    "payment_required",
                    "prepayment",
                )
            )
            or no.status == 402
        ):
            return Trouble(
                "sign_in", f"{name} says there is no money left for this key, or its spending limit is reached."
            )
        if no.status == 401 or "api key not valid" in low or "api_key_invalid" in low:
            return Trouble("sign_in", f"{name} doesn't take the key. Put in a new one in the setup.")
        if no.status == 429:
            wait = no.wait or 30
            words = (
                "too many questions for this key right now"
                if wait < 3600
                else "today's questions for this key are used up"
            )
            return Trouble("busy", f"{name} says: {words}.", ms(wait))
        if no.status == 403:
            return Trouble("sign_in", f"{name} doesn't let this key use {model}. Pick another model in the setup.")
        if no.status == 404 or "model_not_found" in low:
            return Trouble("sign_in", f"{name} has no {model} for this kind of use. Pick another model in the setup.")
        if no.status >= 500 or no.status == 408:
            return Trouble("busy", f"{name} has trouble of its own right now.", ms(no.wait or 30))
        if any(
            word in low
            for word in ("context length", "context_length", "too long", "too many tokens", "maximum context")
        ):
            return Trouble("too_long", f"The page is too long for {model}.")
        return Trouble("fault", f"{name} couldn't answer (it said {no.status}).")


class Anthropic(Company):
    ways = {
        "end_turn": "done",
        "stop_sequence": "done",
        "max_tokens": "too_long",
        "model_context_window_exceeded": "too_long",
        "refusal": "refused",
        "schema_enforcement_failed": "broken",
    }

    def path(self, question):
        return "/v1/messages"

    def headers(self, question):
        return {"x-api-key": question.key or "", "anthropic-version": "2026-10-21"}

    def body(self, question, without):
        config = {}
        if "ponder" not in without:  # the newest ones always think a little, so tell them: a little
            config["effort"] = "low"
        if question.shape and "shape" not in without:
            config["format"] = {"type": "json_schema", "schema": loose(question.shape)}
        return {
            "model": question.model,
            "max_tokens": ANSWER + PONDER,
            "stream": True,
            "system": question.system,
            "messages": [{"role": "user", "content": question.user}],
            **({"output_config": config} if config else {}),
        }

    def piece(self, event):
        kind = event.get("type")
        if kind == "message_start":
            used = event["message"].get("usage") or {}
            yield Piece(
                tokens_in=sum(
                    used.get(name) or 0
                    for name in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
                )
            )
        elif kind == "content_block_delta" and event["delta"].get("type") == "text_delta":
            yield Piece(event["delta"].get("text") or "")
        elif kind == "message_delta":
            why = event["delta"].get("stop_reason")
            yield Piece(
                tokens_out=(event.get("usage") or {}).get("output_tokens"),
                end=self.ways.get(why, "done") if why else None,
            )


class Bedrock(Anthropic):
    """Claude in somebody's own AWS account."""

    def __init__(self, company):
        super().__init__(company)
        self.region = company["region"]

    def door(self, question, path, data):
        host = urlsplit(self.address).netloc
        return {"anthropic-version": "2023-06-01"} | bedrock.headers(
            question.key or "", self.region, "POST", host, path, data
        )

    def trouble(self, no, model):
        if "still being processed" in no.low:           # the very first question to a model signs a contract for it
            words = "Amazon is still setting up this model for your AWS account. That takes up to 15 minutes, once."
            return Trouble("gone", f"{words} Then try again with the same one.", ms(5 * 60))
        if no.status == 429 and "per day" in no.low:
            words = "Your AWS account has used up its Bedrock tokens for a day. New accounts often begin with none."
            return Trouble("busy", f"{words} Ask for more in the AWS console, under Service Quotas.", ms(5 * 60))
        if "explicit deny" in no.low:                   # no policy helps against that
            words = f"A rule of your AWS account forbids {model}. Pick another model in the setup, best one without"
            return Trouble("sign_in", f"{words} Global in its name, or ask whoever looks after the account.")
        if known := bedrock.trouble(no.low):
            return Trouble("sign_in", known[0])
        if "not authorized to perform" in no.low:
            words = f"This key may not use {model} in your AWS account."
            words += " Give its user the policy AmazonBedrockLimitedAccess, or pick another model in the setup."
            return Trouble("sign_in", words)
        if "model identifier" in no.low:
            return Trouble("sign_in", f"{self.name} has no {model} in this region. Pick another model in the setup.")
        return super().trouble(no, model)


class OpenAI(Company):
    ways = {"stop": "done", "length": "too_long", "content_filter": "refused"}

    def path(self, question):
        return "/v1/chat/completions"

    def headers(self, question):
        return {"authorization": f"Bearer {question.key or ''}"}

    def body(self, question, without):
        body = {
            "model": question.model,
            "stream": True,
            "stream_options": {"include_usage": True},
            "store": False,
            "max_completion_tokens": ANSWER + PONDER,
            "messages": [{"role": "system", "content": question.system}, {"role": "user", "content": question.user}],
        }
        if "ponder" not in without:
            body["reasoning_effort"] = "low"
        if question.shape and "shape" not in without:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "look", "strict": True, "schema": question.shape},
            }
        return body

    def piece(self, event):
        for choice in event.get("choices") or []:
            delta, why = choice.get("delta") or {}, choice.get("finish_reason")
            end = "refused" if delta.get("refusal") else self.ways.get(why, "done") if why else None
            yield Piece(delta.get("content") or "", end=end)
        if used := event.get("usage"):
            cost = used.get("cost")
            yield Piece(
                tokens_in=used.get("prompt_tokens"),
                tokens_out=used.get("completion_tokens"),
                cost=float(cost) if isinstance(cost, (int, float)) else None,
            )


class OpenRouter(OpenAI):
    """Passes it on to many companies. `require_parameters` keeps it from those that would ignore the shape."""

    extras = (
        ("ponder", ("effort", "thinking", "reasoning", "requested parameters")),
        ("shape", ("schema", "response_format", "structured", "json", "requested parameters", "no endpoints found")),
    )

    def body(self, question, without):
        body = super().body(question, without)
        for name in ("store", "reasoning_effort", "stream_options"):
            body.pop(name, None)
        body["max_tokens"] = body.pop("max_completion_tokens")
        if "ponder" not in without:
            body["reasoning"] = {"effort": "low", "exclude": True}
        if "response_format" in body:
            body["provider"] = {"require_parameters": True}
        return body


class Gemini(Company):
    ways = {"STOP": "done", "MAX_TOKENS": "too_long"}

    def path(self, question):
        return f"/v1beta/models/{question.model.removeprefix('models/')}:streamGenerateContent?alt=sse"

    def headers(self, question):
        return {"x-goog-api-key": question.key or ""}

    def body(self, question, without):
        config = {"maxOutputTokens": ANSWER + PONDER}
        if "ponder" not in without:
            config["thinkingConfig"] = {"thinkingLevel": "LOW"}
        if question.shape and "shape" not in without:
            config |= {"responseMimeType": "application/json", "responseJsonSchema": question.shape}
        return {
            "systemInstruction": {"parts": [{"text": question.system}]},
            "contents": [{"role": "user", "parts": [{"text": question.user}]}],
            "generationConfig": config,
        }

    def piece(self, event):
        used = event.get("usageMetadata") or {}
        out = (used.get("candidatesTokenCount") or 0) + (used.get("thoughtsTokenCount") or 0)
        yield Piece(
            tokens_in=used.get("promptTokenCount"),
            tokens_out=out or None,
            end="refused" if (event.get("promptFeedback") or {}).get("blockReason") else None,
        )
        for candidate in event.get("candidates") or []:
            text = "".join(
                part.get("text") or ""
                for part in (candidate.get("content") or {}).get("parts") or []
                if not part.get("thought")
            )
            why = candidate.get("finishReason")
            yield Piece(text, end=self.ways.get(why, "refused") if why else None)


def voice(company: dict) -> Company:
    """The right way of speaking for a company, one entry of `companies` in models.yaml."""
    ways = {"anthropic": Anthropic, "bedrock": Bedrock, "gemini": Gemini, "openai": OpenAI}
    return (OpenRouter if company["id"] == "openrouter" else ways[company["speaks"]])(company)


def loose(shape: object) -> object:
    """The same shape without what Anthropic turns down, list lengths and the size of numbers. A remark says it."""
    if isinstance(shape, list):
        return [loose(one) for one in shape]
    if not isinstance(shape, dict):
        return shape
    remarks = {
        "maxLength": "at most {} letters",
        "maxItems": "at most {} of them",
        "minimum": "at least {}",
        "maximum": "at most {}",
    }
    kept = {
        name: {key: loose(one) for key, one in value.items()} if name == "properties" else loose(value)
        for name, value in shape.items()
        if name not in remarks and name != "minLength"
    }
    if kept.get("minItems", 0) > 1:
        kept["minItems"] = 1
    said = [words.format(shape[name]) for name, words in remarks.items() if name in shape]
    if said:
        kept["description"] = ", ".join(filter(None, [kept.get("description"), *said]))
    return kept


# == The line ==


def reach(address: str) -> tuple[http.client.HTTPConnection, str]:
    """(a connection that isn't open yet, the path in front). Goes through the computer's proxy when there is one."""
    parts = urlsplit(address)
    if parts.scheme != "https":
        return http.client.HTTPConnection(parts.hostname, parts.port, timeout=QUIET_SECONDS), parts.path
    proxy = None if urllib.request.proxy_bypass(parts.hostname) else urllib.request.getproxies().get("https")
    if not proxy:
        return http.client.HTTPSConnection(parts.hostname, parts.port, timeout=QUIET_SECONDS), parts.path
    through = urlsplit(proxy if "://" in proxy else "http://" + proxy)
    link = http.client.HTTPSConnection(through.hostname, through.port or 8080, timeout=QUIET_SECONDS)
    headers = {}
    if through.username:
        word = f"{unquote(through.username)}:{unquote(through.password or '')}"
        headers["proxy-authorization"] = "Basic " + b64encode(word.encode()).decode()
    link.set_tunnel(parts.hostname, parts.port or 443, headers)
    return link, parts.path


def _read(reply: http.client.HTTPResponse) -> dict | str:
    text = reply.read(64 << 10).decode("utf-8", "replace")
    try:
        body = json.loads(text)
    except ValueError:
        return text
    if isinstance(body, list) and body:  # Gemini puts its error into a list when it was asked for a stream
        body = body[0]
    return body if isinstance(body, dict) else text


def _wait(reply: http.client.HTTPResponse) -> float | None:
    """Retry-After in seconds."""
    found = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*", reply.headers.get("retry-after") or "")
    return min(float(found[1]), 24 * 3600) if found else None


def _status(error: object) -> int:
    """The status an error in the middle of a stream would have had."""
    if not isinstance(error, dict):
        return 500
    code, kind = error.get("code"), str(error.get("type"))
    if isinstance(code, int) and 400 <= code < 600:
        return code
    return {
        "overloaded_error": 529,
        "rate_limit_error": 429,
        "authentication_error": 401,
        "billing_error": 402,
        "permission_error": 403,
        "not_found_error": 404,
        "invalid_request_error": 400,
    }.get(kind, 500)
