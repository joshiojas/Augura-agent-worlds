// Everybody is asked exactly what the world asks them, and nothing else.
//
// The world sends a question as one packed word: look:<base64 of {"system", "user"}>:look. Packed, because OpenClaw
// reads what it gets like a chat: it would act on "/new", look for files behind "@" and add the date. Here it is
// unpacked right before it goes out: `system` becomes the whole system prompt and `user` the only message. A question
// that can't be unpacked is not asked at all.
//
// Every question is a session of its own that lives in memory only. When it is answered it is cleared away, otherwise a
// day of questions would fill the memory. Whatever somebody has to remember stands in the question itself.
import { join } from "node:path";
import { definePluginEntry } from "openclaw/plugin-sdk/plugin-entry";
import { cleanupSessionLifecycleArtifacts } from "openclaw/plugin-sdk/session-store-runtime";

const PACKED = /look:([A-Za-z0-9+/=]+):look/;
const PASSING = /^agent:[^:]+:dashboard:incognito-/;
const CLEAR_AFTER_MS = [1_000, 10_000, 60_000]; // the answer goes out first, and a session can still be busy after it

export function unpack(text) {
  const found = PACKED.exec(text ?? "");
  if (!found) throw new Error("only-their-words: this question doesn't come from the world");
  const { system, user } = JSON.parse(Buffer.from(found[1], "base64").toString("utf8"));
  if (typeof system !== "string" || typeof user !== "string") throw new Error("only-their-words: no words in it");
  return { system, user };
}

function textOf(message) {
  const { content } = message ?? {};
  return typeof content === "string" ? content : (content ?? []).map((part) => part?.text ?? "").join("\n");
}

export function onlyTheirWords(payload) {
  if (typeof payload.prompt === "string") {
    // On the way to Claude Code. It got its system prompt in before_prompt_build already.
    const { prependContext, appendContext, ...rest } = payload;
    return { ...rest, prompt: unpack(payload.prompt).user };
  }
  const { system, user } = unpack(textOf(payload.messages?.findLast((message) => PACKED.test(textOf(message)))));
  return { ...payload, messages: [{ role: "system", content: system }, { role: "user", content: user }] };
}

function clearAway(api, { agentId, sessionKey }, tries = CLEAR_AFTER_MS) {
  if (!tries.length || !PASSING.test(sessionKey ?? "")) return;
  const folder = join(api.runtime.state.resolveStateDir(), "agents", agentId, "agent");
  const session = { agentId, sessionKey, storePath: join(folder, "incognito-openclaw-agent.sqlite") };
  setTimeout(() => {
    cleanupSessionLifecycleArtifacts(session).catch(() => clearAway(api, { agentId, sessionKey }, tries.slice(1)));
  }, tries[0]).unref();
}

export default definePluginEntry({
  id: "only-their-words",
  name: "Only their words",
  description: "Everybody is asked exactly what the world asks them, and nothing else.",
  register(api) {
    // Without this plugin no question comes through whole, so whoever wants to know if OpenClaw is ready asks here.
    api.registerHttpRoute({
      path: "/only-their-words",
      match: "exact",
      auth: "plugin", // everybody may ask, there is nothing to learn
      handler: (_question, answer) => {
        answer.writeHead(200, { "content-type": "application/json" });
        answer.end('{"ready": true}');
        return true;
      },
    });
    api.on("before_prompt_build", async (event) => ({ systemPrompt: unpack(event.prompt).system }));
    api.on("before_model_request", async (event) => ({ payload: onlyTheirWords(event.payload) }));
    api.on("agent_end", async (_event, context) => clearAway(api, context));
  },
});
