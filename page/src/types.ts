// What the engine tells the page. The engine writes it in engine/worlds/picture.py, and a test there checks it against this file.
// Times are milliseconds since 1970 of the real clock, unless the name says `clock`: that is the world's own, "18:04".
// Money is whole coins. A person's `id` is the name of their folder: "sharda".

export interface State {
  version: string
  stage: 'setup' | 'living' // living also while paused
  setup: Setup
  picture: Picture | null // null until a world was started
  trouble?: string // a part of the engine itself broke. A whole sentence, and the rest goes on
}

// == Setup ==

export interface Setup {
  ai: ChosenAI | null
  trial: Trial | null // the last time the chosen AI was tried
  ollama: { state: 'looking' | 'found' | 'missing'; version?: string; words?: string; models: LocalModel[]; pull: Pull | null }
  advice: { memory_gb: number | null; models: Advice[] } // which local models fit this computer, best first
  providers: Provider[] // the AI companies one can bring a key for
  claude: { state: 'off' | 'starting' | 'signed_out' | 'signed_in'; words?: string; command: string }
  worlds: WorldCard[]
  limits: Limits
  making: Making | null // the world somebody is making by talking
}
export interface ChosenAI { kind: 'ollama' | 'key' | 'claude'; provider?: string; model: string; words: string } // words: "qwen3.5 on this computer"
export interface Trial { state: 'running' | 'good' | 'slow' | 'bad'; seconds?: number; words: string; said?: string } // said: what somebody answered, word for word
export interface LocalModel { name: string; gb: number; fits: boolean; words?: string }
export interface Advice { name: string; gb: number; needs_gb: number; words: string; here: boolean; fits: boolean; best: boolean }
export interface Pull { model: string; percent: number | null; words: string; failed?: boolean }
export interface Provider { id: string; name: string; key_page: string; has_key: boolean; models: { id: string; name: string; suggested?: boolean }[]; words?: string }
export interface WorldCard { id: string; title: string; line: string; people: { id: string; name: string; role: string; color: string }[]; begins: string; problems: string[]; mine?: boolean; can_change?: boolean } // mine: made on this page. can_change: by talking
export interface Making {
  talk: { id: number; who: 'you' | 'maker'; say: string }[] // the last 80
  state: 'waiting' | 'busy' | 'stuck' // waiting: for you
  words: string // busy: what it is writing. stuck: why it doesn't go on, and what to do
  done: number; of: number // so many things are written, of so many
  draft: Sketch | null // null until the place is made up
  begun: boolean // the questions are over and it is written
  ready: boolean // it could be kept as it is
  undo: boolean // the last change can be taken back
  saved: boolean // it stands on the list already and is being changed
  hint?: string // what somebody with a small AI should know
}
export interface Sketch { id: string; title: string; line: string; begins: string; people: { id: string; name: string; role: string; color: string }[]; places: { name: string; line: string }[] }
export interface Limits { thoughts_a_day: number; tokens_a_day: number | null; pace: 'calm' | 'lively' }

// == A living world ==

export interface Picture {
  world: { id: string; title: string; line: string; scene: string | null; money: { sign: string; one: string; many: string } }
  clock: string // the world's clock
  clock_ahead: number // ms the world's clock is ahead of the real one, so the page can go on counting by itself
  zone: string // the time zone the world's clock is read in
  day: number // the first day is 1
  night: boolean
  paused: null | 'you' | 'limit' | 'ai' // who stopped it: the watcher, the daily limit, or an AI that doesn't answer
  ai: { words: string; state: 'fine' | 'slow' | 'gone'; trouble?: string; seconds: number | null; today: { thoughts: number; tokens: number; cost: number | null } }
  people: Person[]
  places: { id: string; name: string; line?: string; private: boolean }[]
  feed: Event[] // the newest last, 120 at most
  chats: Chat[]
  jobs: Job[]
  shop: { id: string; name: string; price: number; energy: number; at: string }[]
}
export interface Person {
  id: string; name: string; age: number; role: string; color: string
  at: string // a place
  state: 'up' | 'thinking' | 'busy' | 'asleep' // busy: at work or on the way
  doing: string // in plain words: "serving chai until 19:10"
  feeling: string; thought: string; thought_at: number | null
  purse: number; earned_today: number; spent_today: number
  energy: number // 0 to 100
  rent: { each_day: number; unpaid_nights: number; room?: boolean } // room false: lost it, and gets it back for what is owed
  knows: { id: string; line: string }[]
  about: string // the first lines of who they are, for the watcher
}
export interface Event {
  id: number; at: number; clock: string; day: number
  kind: 'say' | 'text' | 'go' | 'work' | 'buy' | 'give' | 'job' | 'rent' | 'sleep' | 'wake' | 'chat' | 'note' | 'computer' | 'you' | 'world'
  who: string | null; to?: string // a person, or a chat's id
  place?: string
  words: string // a whole sentence: "Raju texted Sharda." or "Meera bought a chai for ₹10."
  said?: string // the exact words, when something was said or written
}
export interface Chat { id: string; name: string | null; who: string[]; last_at: number; messages: Message[] } // name null: just the two. The last 40
export interface Message { id: number; at: number; clock: string; day: number; who: string; say: string }
export interface Job {
  id: string; what: string; pay: number; from: string | null // null: from outside, or from you
  state: 'open' | 'taken' | 'handed_in' | 'paid' | 'taken_down'; who: string | null; work?: string; waits_for_you: boolean
}

// GET /api/person?who=sharda
export interface PersonMore {
  id: string; soul: string
  diary: { at: number; clock: string; day: number; feeling: string; thought: string }[] // the newest first
  money: { at: number; clock: string; day: number; words: string; much: number; left: number }[]
  remembers: { about: string; note: string; at: number }[]
  files: { name: string; bytes: number; changed: number }[]
  trouble: { at: number; clock: string; words: string }[] // steps that didn't work, and why
}

// POST /api/do, always one of these. The answer is {ok: true, words?} or {ok: false, words}
export type Do =
  | { do: 'use_ollama'; model: string }
  | { do: 'pull'; model: string }
  | { do: 'stop_pull' }
  | { do: 'look_for_ollama' }
  | { do: 'use_key'; provider: string; key?: string; model?: string } // without a model: keep the key and fetch the list of models
  | { do: 'forget_key'; provider: string }
  | { do: 'use_claude'; on: boolean }
  | { do: 'try_ai' }
  | { do: 'limits'; limits: Limits }
  | { do: 'start'; world: string; clock: 'now' | 'story'; zone: string } // story: the clock begins at the hour in which the story opens
  | { do: 'make_world'; world?: string } // begins a talk, or goes on with the one there is. world: one of your own, to change it
  | { do: 'make_say'; words: string }
  | { do: 'make_write' } // no more questions, write it
  | { do: 'make_again' } // go on after it got stuck
  | { do: 'make_undo' } // takes the last change back, and a second time brings it back
  | { do: 'make_keep' } // it stands on the list from now on
  | { do: 'make_drop'; sure: true } // what isn't kept is gone
  | { do: 'delete_world'; world: string; sure: true } // only one of your own
  | { do: 'pause' } | { do: 'go_on' }
  | { do: 'start_over'; sure: true } // everybody and everything they own is deleted. A copy is kept
  | { do: 'note'; to: string; words: string; from: string } // from: whatever name you sign with, or ""
  | { do: 'gift'; to: string; much: number; words?: string }
  | { do: 'job'; what: string; pay: number }
  | { do: 'pay_job'; id: string } | { do: 'send_back'; id: string; why: string } | { do: 'take_down'; id: string }
