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
