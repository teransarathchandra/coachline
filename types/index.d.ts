export type PaneLine = [section: string, kind: string, text: string, right: string, action: string | null]

export type PaneEntry = {
  key: string
  stamp: string
  glyph: string
  state: string
  words: string
  text: string
  after: string
  lines: PaneLine[]
}

export type PaneState = {
  ai: boolean
  research: boolean
  researching: boolean
  auto_open: boolean
  session: string | null
  entries: PaneEntry[]
  patterns: string[]
  skill: string | null
  notice: string | null
  hints?: boolean
  // what Enter does first here (hold): rewrite falls back to vague without Claude
  hold?: 'off' | 'vague' | 'rewrite'
  // hold rewrite: Claude's better version of a prompt not sent yet, until a prompt is sent in this session
  unsent?: PaneEntry | null
  library?: { id: string; text: string; uses: number }[]
  // a new session (no prompts yet): this folder's recent handoffs, the Tab suggestion, a handoff to offer for the last session here
  handoffs?: {
    continue: { id: string; date: string; goal: string; text: string }[]
    suggest: string | null
    offer: { session: string; date: string; prompts: number } | null
  } | null
  // the command that proves work here is done (null: none known) and the sentence a prompt carries for it
  check?: { command: string | null; line: string } | null
  // the done check: the last turn edited files and said done with no test, build or run after; the prompt that asks for proof
  proof?: { key: string; text: string; check: string | null; prompt?: string } | null
  wasted?: string | null
}

declare module 'claude-code' {
  interface PluginState {
    coachline: {
      state: PaneState | null
      error: string
      sel: number
      full: boolean
      showPatterns: boolean
      showLibrary: boolean
      closed: boolean
      msg: string
      hint: { draft: string; tail: string | null; hint: string | null; hold: boolean } | null
    }
  }
}
