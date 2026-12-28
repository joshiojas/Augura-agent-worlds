"""How every AI is asked, against stand-ins that answer like the documentation of its company says."""

import json
import threading
import time
import unittest

from worlds import speak
from worlds.speak import Question, Trouble

from ai_help import SHAPE, Server, events, ollama_says, until

ANSWER = '{"feeling": "calm", "thought": "Chai — अच्छा", "do": []}'


def question(shape=SHAPE, model="m-1", system="You are Raju.", user="What now?"):
    return Question(system, user, shape, model, "sk-very-secret")


class Speak(unittest.TestCase):
    def serve(self, answer):
        server = Server(answer)
        self.addCleanup(server.close)
        return server

    def ask(self, voice, asked=None, opened=lambda end: None):
        pieces = list(voice.ask(asked or question(), opened))
        last = lambda name: next(
            (getattr(piece, name) for piece in reversed(pieces) if getattr(piece, name) is not None), None
        )
        return "".join(piece.text for piece in pieces), last("tokens_in"), last("tokens_out"), last("cost"), last("end")

    def company(self, id, answer):
        speaks = {"openrouter": "openai"}.get(id, id)
        server = self.serve(answer)
        return speak.voice({"id": id, "name": id.title(), "address": server.address, "speaks": speaks}), server

    def trouble(self, id, status, error, headers=None):
        voice, _ = self.company(id, lambda path, body, head, send: send(status, error, headers))
        with self.assertRaises(Trouble) as caught:
            self.ask(voice)
        self.assertNotIn("sk-very-secret", caught.exception.words)
        return caught.exception


class Local(Speak):
    def test_everything_that_matters_is_in_the_question(self):
        server = self.serve(lambda path, body, headers, send: send(200, ollama_says(ANSWER)))
        self.assertEqual(self.ask(speak.Ollama(server.address)), (ANSWER, 100, 20, None, "done"))
        path, body, _ = server.asked[0]
        self.assertEqual(path, "/api/chat")
        self.assertEqual(body["format"], SHAPE)
        self.assertIs(body["think"], False)
        self.assertEqual(body["options"], {"num_ctx": 8192, "num_predict": 1000})
        self.assertEqual(
            [(said["role"], said["content"]) for said in body["messages"]],
            [("system", "You are Raju."), ("user", "What now?")],
        )

    def test_the_page_only_grows_because_another_size_loads_the_model_again(self):
        server = self.serve(lambda path, body, headers, send: send(200, ollama_says(ANSWER)))
        voice = speak.Ollama(server.address)
        for user in ("short", "long " * 7000, "short"):
            self.ask(voice, question(user=user))
        self.assertEqual([body["options"]["num_ctx"] for _, body, _ in server.asked], [8192, 16384, 16384])

    def test_an_answer_that_did_not_fit(self):
        server = self.serve(lambda path, body, headers, send: send(200, ollama_says(ANSWER, why="length")))
        self.assertEqual(self.ask(speak.Ollama(server.address))[-1], "too_long")

    def test_what_goes_wrong(self):
        for status, said, kind, words in (
            (404, "model 'm-1' not found", "sign_in", "m-1"),
            (500, "model requires more system memory", "sign_in", "memory"),
            (503, "server busy", "busy", "too much"),
            (500, "strange", "fault", "strange"),
        ):
            server = self.serve(lambda path, body, headers, send: send(status, {"error": said}))
            with self.assertRaises(Trouble) as caught:
                self.ask(speak.Ollama(server.address))
            self.assertEqual(caught.exception.kind, kind)
            self.assertIn(words, caught.exception.words)
        server = self.serve(
            lambda path, body, headers, send: send(
                200, ['{"message": {"content": "{"}}\n', '{"error": "out of memory"}\n']
            )
        )
        with self.assertRaises(Trouble) as caught:
            self.ask(speak.Ollama(server.address))
        self.assertEqual(caught.exception.kind, "sign_in")

    def test_nobody_there(self):
        for address in ("http://127.0.0.1:9", "unix:/nowhere/ollama.sock"):
            with self.assertRaises(Trouble) as caught:
                self.ask(speak.Ollama(address))
            self.assertEqual(caught.exception.kind, "gone")

    def test_it_can_be_broken_off_before_the_first_word(self):
        gate = threading.Event()
        self.addCleanup(gate.set)
        server = self.serve(lambda path, body, headers, send: gate.wait(20))
        enders, began = [], time.monotonic()
        threading.Thread(target=lambda: (until(lambda: server.asked), enders[0]()), daemon=True).start()
        with self.assertRaises(Trouble):
            self.ask(speak.Ollama(server.address), opened=enders.append)
        self.assertLess(time.monotonic() - began, 5)


class Companies(Speak):
    def test_anthropic(self):
        voice, server = self.company(
            "anthropic",
            lambda path, body, headers, send: send(
                200,
                events(
                    {
                        "type": "message_start",
                        "message": {"usage": {"input_tokens": 90, "cache_read_input_tokens": 10, "output_tokens": 1}},
                    },
                    {"type": "content_block_start", "index": 0, "content_block": {"type": "thinking", "thinking": ""}},
                    {"type": "content_block_delta", "index": 0, "delta": {"type": "thinking_delta", "thinking": "hm"}},
                    {"type": "ping"},
                    {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": ANSWER[:9]}},
                    {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": ANSWER[9:]}},
                    {"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": {"output_tokens": 40}},
                    {"type": "message_stop"},
                    done=False,
                ),
            ),
        )
        self.assertEqual(self.ask(voice), (ANSWER, 100, 40, None, "done"))
        path, body, headers = server.asked[0]
        self.assertEqual(
            (path, headers["x-api-key"], body["system"]), ("/v1/messages", "sk-very-secret", "You are Raju.")
        )
        self.assertIn("anthropic-version", headers)
        shape = json.dumps(body["output_config"]["format"]["schema"])
        for word in ("minimum", "maximum", "maxItems", "maxLength"):
            self.assertNotIn(f'"{word}"', shape)
        self.assertIn("at most 160 letters", shape)
        self.assertNotIn("temperature", body)

    def test_openai(self):
        voice, server = self.company(
            "openai",
            lambda path, body, headers, send: send(
                200,
                events(
                    {
                        "choices": [{"delta": {"role": "assistant", "content": ""}, "finish_reason": None}],
                        "usage": None,
                    },
                    {"choices": [{"delta": {"content": ANSWER}, "finish_reason": None}], "usage": None},
                    {"choices": [{"delta": {}, "finish_reason": "stop"}], "usage": None},
                    {"choices": [], "usage": {"prompt_tokens": 100, "completion_tokens": 40}},
                ),
            ),
        )
        self.assertEqual(self.ask(voice), (ANSWER, 100, 40, None, "done"))
        path, body, headers = server.asked[0]
        self.assertEqual((path, headers["authorization"]), ("/v1/chat/completions", "Bearer sk-very-secret"))
        self.assertEqual(body["response_format"]["json_schema"]["schema"], SHAPE)
        self.assertIs(body["store"], False)
        self.assertNotIn("max_tokens", body)

    def test_openrouter_says_what_it_costs(self):
        voice, server = self.company(
            "openrouter",
            lambda path, body, headers, send: send(
                200,
                [
                    ": OPENROUTER PROCESSING\n\n",
                    *events(
                        {"choices": [{"delta": {"content": ANSWER}, "finish_reason": "stop"}]},
                        {"choices": [], "usage": {"prompt_tokens": 100, "completion_tokens": 40, "cost": 0.0002}},
                    ),
                ],
            ),
        )
        self.assertEqual(self.ask(voice), (ANSWER, 100, 40, 0.0002, "done"))
        body = server.asked[0][1]
        self.assertEqual(body["provider"], {"require_parameters": True})
        self.assertIn("max_tokens", body)

    def test_gemini(self):
        voice, server = self.company(
            "gemini",
            lambda path, body, headers, send: send(
                200,
                events(
                    {
                        "candidates": [{"content": {"parts": [{"text": "hm", "thought": True}, {"text": ANSWER[:5]}]}}],
                        "usageMetadata": {"promptTokenCount": 100},
                    },
                    {
                        "candidates": [{"content": {"parts": [{"text": ANSWER[5:]}]}, "finishReason": "STOP"}],
                        "usageMetadata": {
                            "promptTokenCount": 100,
                            "candidatesTokenCount": 30,
                            "thoughtsTokenCount": 10,
                        },
                    },
                    done=False,
                ),
            ),
        )
        self.assertEqual(self.ask(voice, question(model="gem-1")), (ANSWER, 100, 40, None, "done"))
        path, body, headers = server.asked[0]
        self.assertEqual(path, "/v1beta/models/gem-1:streamGenerateContent?alt=sse")
        self.assertEqual(headers["x-goog-api-key"], "sk-very-secret")
        self.assertEqual(body["generationConfig"]["responseJsonSchema"], SHAPE)

    def test_a_refusal_is_not_an_answer(self):
        voice, _ = self.company(
            "anthropic",
            lambda path, body, headers, send: send(
                200,
                events(
                    {"type": "message_delta", "delta": {"stop_reason": "refusal"}, "usage": {"output_tokens": 3}},
                    done=False,
                ),
            ),
        )
        self.assertEqual(self.ask(voice)[-1], "refused")
        voice, _ = self.company(
            "gemini",
            lambda path, body, headers, send: send(
                200, events({"promptFeedback": {"blockReason": "SAFETY"}}, done=False)
            ),
        )
        self.assertEqual(self.ask(voice)[-1], "refused")
        voice, _ = self.company(
            "openai",
            lambda path, body, headers, send: send(
                200,
                events(
                    {"choices": [{"delta": {"refusal": "I can't"}, "finish_reason": None}]},
                    {"choices": [{"delta": {}, "finish_reason": None}]},
                ),
            ),
        )
        self.assertEqual(self.ask(voice)[-1], "refused")

    def test_what_a_model_does_not_know_is_left_out_from_then_on(self):
        def answer(path, body, headers, send):
            if "reasoning_effort" in body:
                return send(
                    400,
                    {
                        "error": {
                            "message": "Unsupported parameter: 'reasoning_effort' is not supported with this model."
                        }
                    },
                )
            if "response_format" in body:
                return send(
                    400,
                    {"error": {"message": "'response_format' of type 'json_schema' is not supported with this model."}},
                )
            send(200, events({"choices": [{"delta": {"content": ANSWER}, "finish_reason": "stop"}]}))

        voice, server = self.company("openai", answer)
        self.assertEqual(self.ask(voice)[0], ANSWER)
        self.assertEqual(self.ask(voice)[0], ANSWER)
        self.assertEqual(len(server.asked), 4)  # three to find out, one after that

    def test_what_goes_wrong(self):
        error = lambda message, **more: {"error": {"message": message, **more}}
        for id, status, body, kind in (
            ("anthropic", 401, error("invalid x-api-key", type="authentication_error"), "sign_in"),
            ("anthropic", 400, error("Your credit balance is too low to access the Anthropic API."), "sign_in"),
            ("anthropic", 404, error("model: m-1", type="not_found_error"), "sign_in"),
            ("anthropic", 529, error("Overloaded", type="overloaded_error"), "busy"),
            ("openai", 401, error("Incorrect API key provided: sk-very-secret", code="invalid_api_key"), "sign_in"),
            ("openai", 429, error("You exceeded your current quota", type="insufficient_quota"), "sign_in"),
            ("openai", 429, error("Rate limit reached", code="rate_limit_exceeded"), "busy"),
            ("openai", 400, error("maximum context length is 8000 tokens", code="context_length_exceeded"), "too_long"),
            (
                "gemini",
                400,
                error("API key not valid. Please pass a valid API key.", status="INVALID_ARGUMENT"),
                "sign_in",
            ),
            ("gemini", 503, error("The model is overloaded."), "busy"),
            ("openrouter", 402, error("Insufficient credits"), "sign_in"),
            ("openrouter", 500, "<html>oops</html>", "busy"),
        ):
            with self.subTest(id=id, status=status):
                self.assertEqual(self.trouble(id, status, body).kind, kind)

    def test_they_say_when_to_come_back(self):
        trouble = self.trouble("openai", 429, {"error": {"message": "Rate limit"}}, {"retry-after": "7"})
        self.assertAlmostEqual(trouble.again_at, speak.ms(7), delta=2000)

    def test_trouble_in_the_middle_of_an_answer(self):
        voice, _ = self.company(
            "openrouter",
            lambda path, body, headers, send: send(
                200,
                events(
                    {"choices": [{"delta": {"content": "{"}}]},
                    {"error": {"code": 429, "message": "upstream"}, "choices": []},
                ),
            ),
        )
        with self.assertRaises(Trouble) as caught:
            self.ask(voice)
        self.assertEqual(caught.exception.kind, "busy")
        voice, _ = self.company(
            "anthropic",
            lambda path, body, headers, send: send(
                200,
                events({"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}}, done=False),
            ),
        )
        with self.assertRaises(Trouble) as caught:
            self.ask(voice)
        self.assertEqual(caught.exception.kind, "busy")

    def test_no_internet(self):
        voice = speak.voice({"id": "openai", "name": "OpenAI", "address": "http://127.0.0.1:9", "speaks": "openai"})
        with self.assertRaises(Trouble) as caught:
            self.ask(voice)
        self.assertEqual(caught.exception.kind, "gone")


class Loose(unittest.TestCase):
    def test_only_the_rules_go_and_never_a_field_with_such_a_name(self):
        shape = {
            "type": "object",
            "properties": {
                "minimum": {"type": "integer", "minimum": 2, "maximum": 5},
                "list": {"type": "array", "minItems": 2},
            },
        }
        self.assertEqual(
            speak.loose(shape),
            {
                "type": "object",
                "properties": {
                    "minimum": {"type": "integer", "description": "at least 2, at most 5"},
                    "list": {"type": "array", "minItems": 1},
                },
            },
        )


if __name__ == "__main__":
    unittest.main()
