# Samvad — Web UI Design System ("Midnight Console")

The one rule that drives everything: **color = who is speaking.** Every state of
the conversation owns a color, so a founder glancing at a screen recording
understands the demo without reading a word.

## 1. Design tokens

### Palette

| Token | Value | Used for |
|---|---|---|
| `bg-0` | `#0B0E14` | page background |
| `surface-1` | `#12161F` | panels / modal |
| `surface-2` | `#161A23` | cards inside panels |
| `surface-3` | `#1C2130` | pills, inputs, code |
| `border` | `#232A38` | hairlines, card borders |
| `border-strong` | `#334155` | modal border |
| `text-1` | `#E6E9EF` | primary text |
| `text-2` | `#8B93A1` | labels, subtitles |
| `text-3` | `#4B5563` | empty states, muted |
| `accent-blue` | `#2563EB` | primary action (Start) |
| `state-green` | `#10B981` | **user_speaking** |
| `state-amber` | `#F59E0B` | **agent_speaking** |
| `state-red` | `#EF4444` | barge-in / errors / flash |
| `handoff-red` | `#DC2626` | escalation badges, Stop |
| `bc-violet` | `#A78BFA` | backchannel lines |
| `desk-orange` | `#D97706` | Agent desk button, human turns |
| `ok-green` | `#16A34A` | Accept call |

### Color = state (the legend you show in the video)

```
green  → the human is speaking
amber  → the AI is speaking
violet → backchannel ("acha…")
red    → interruption or escalation
```

### Typography

- UI: `-apple-system, system-ui, sans-serif` (no webfonts — zero latency, zero flash)
- Data/state/code: `ui-monospace, monospace`
- Scale: `11px` micro-labels (uppercase, letter-spacing .08em) · `13px` body/feeds ·
  `14px` buttons · `16px` modal titles · `20px` page title

### Shape & spacing

- Radius: `8px` controls · `10px` cards · `12px` modal
- Spacing scale: `4 / 8 / 12 / 16 / 24`
- Borders over shadows: 1px hairlines on dark; shadow only on the modal
  (`0 20px 60px rgba(0,0,0,.6)`)
- Panels get no shadow — depth comes from surface lightness steps

## 2. Layout

```
┌──────────────────────────────────────────────────────────────┐
│ Samvad            [Start] [Stop]  ●state-pill  ⚡flash  [Agent desk (1)] │
├──────────────────┬──────────────────┬────────────────────────┤
│ TRANSCRIPT       │ DYNAMICS FEED    │ HUMAN HANDOFF          │
│ You: …           │ stopped in 240ms │ [ESCALATION · WARM]    │
│ (caller lines)   │ bc: "acha…"      │ trigger · intent · conf│
│                  │ escalation: …    │ why-the-call-is-here   │
│                  │                  │ AI status → view raw   │
└──────────────────┴──────────────────┴────────────────────────┘
        (desk popup = modal overlay on the same tab)
┌─ Agent desk ──────────────────────────────── ✕ ─┐
│ INCOMING ESCALATION      │ LIVE CALL            │
│ packet card + suggested  │ caller lines (live)  │
│ opening line [Accept]    │ [say…][Speak]        │
│                          │ [Return to AI]       │
└──────────────────────────────────────────────┘
```

## 3. Component specs

**State pill** — monospace, `surface-3`, 6px/12px padding; text + border color
follows the current FSM state. It is the hero component: it makes the FSM
*visible*.

**Buttons** — 10px/18px padding, radius 8. Start `accent-blue` · Stop
`handoff-red` · Agent desk `desk-orange` with a count badge. Disabled =
`#374151` + default cursor. Hover: brightness(1.1).

**Dynamics feed lines** — one row per event, newest first, colored by type:
`.you` blue-ish caller echoes · `.stopmark` red (`stopped mid-word in 240ms`) ·
`.bc` violet italic (`bc: "acha…"`) · system lines text-2.

**Handoff console card** (caller view) — `#1A0F10` surface, `#7F1D1D` border.
Badge pill `ESCALATION · WARM`. Meta row: trigger · intent · confidence.
Sections in micro-caps: *Why the call is here*, *AI status*, then the
`view raw packet` ghost button toggling the raw JSON `<pre>` (engineers get
the JSON, founders get the card).

**Agent desk modal** — dim backdrop `rgba(0,0,0,.65)`, centered card
`min(860px, 92vw)`. Two columns: *Incoming escalation* (packet card +
suggested opening line prefilled in the input + Accept) and *Live call*
(log + say-input + Speak + Return-to-AI). Status line in amber at the bottom
(`connected (waited 812ms) — caller's AI is paused`).

**Inputs** — `surface-3` background, 1px `#374151` border, radius 8, 13px text.
Suggested-opening-line is prefilled, never forced.

## 4. Motion rules (for the demo video)

- State pill changes are instant — the video reads them as cuts.
- `agent_stopped` flash: red text, visible 2.5s, then gone. It appears the
  moment TTS is killed — sync it with the audible cut.
- Desk modal: no fancy animation; a 120ms fade is plenty. Escalation should
  feel like an alert, not a marketing popup.
- No emoji, no confetti, no glassmorphism. The credibility is the numbers.

## 5. Accessibility & practical notes

- Contrast: text-1 on bg-0 ≈ 15:1; text-2 ≈ 5.9:1 (passes AA at 13px+).
- The demo is screen-recorded at 2× — keep min font 13px.
- The desk badge (red dot + count) must be visible even while the modal is
  closed — that's how a viewer notices the takeover hook.
