# Samvad — Web UI Design System ("Editorial Warm")

**Direction: Wispr Flow DNA × shadcn token system.** Wispr's cream editorial
calm, floating call-bar, and event-chip pattern; shadcn's token architecture
(`background/card/muted/primary/destructive/ring/border/radius`) with
warm-neutral values. Light theme — it stands out in a feed full of dark
AI demos, and the serif/italic hero echoes Wispr's "Don't type, *just speak*"
as Samvad's "Don't wait, *just interrupt.*"

The one rule that survives every revision: **color = who is speaking.**

## 1. Tokens (shadcn architecture, warm values)

| Token | Value | Used for |
|---|---|---|
| `background` | `#FAF8F4` (cream) | page |
| `foreground` | `#1C1917` (ink) | text |
| `card` | `#FFFFFF` | panels, bubbles |
| `muted` / `muted-fg` | `#F4F0E8` / `#78716C` | chips, empty states, labels |
| `border` / `input` / `ring` | `#E7E2D9` / `#DDD6CB` / `#A8A29E` | hairlines, inputs, focus |
| `primary` | `#1C1917` → hover `#33302B` | main actions (Start, Accept, Speak) |
| `destructive` | `#DC2626` (+ soft `#FEF2F2`, border `#FECACA`) | Stop, barge-in, escalation |
| `radius` | 12px (999px for pills) | cards vs pills |

State colors (light-tuned): user `#059669` · agent `#B45309` ·
backchannel `#7C3AED` (soft `#F5F3FF`) · desk `#C2410C`.

Typography: serif display (Georgia) for the hero + modal title, with *italic
emphasis words* — the Wispr editorial signature. Sans (system) everywhere else,
monospace only for state, latency numbers, packet meta. Scale 10.5/12/12.5/13.5/21/34.

## 2. Layout

```
┌ hero (serif) ──────────────────────────────────────────────┐
│ Samvad                                                     │
│ Don't wait, just interrupt.                                │
│ usage hints (muted)                                        │
└────────────────────────────────────────────────────────────┘
┌ floating control pill (card + shadow) ─────────────────────┐
│ [Start] [Stop]  (● idle)  ⚡flash   ○ Agent desk (badge)    │
└────────────────────────────────────────────────────────────┘
┌ TRANSCRIPT ─────┐ ┌ DYNAMICS FEED ──┐ ┌ HUMAN HANDOFF ────┐
│ white bubbles   │ │ Wispr-style     │ │ destructive-tinted│
│ per turn        │ │ event chips     │ │ console card      │
└─────────────────┘ └─────────────────┘ └───────────────────┘
        desk = shadcn Dialog modal (same tab, blurred overlay)
```

## 3. The Wispr steals (and why they fit)

1. **Floating control bar** — the Start/Stop/state row lives in one pill-shaped
   card with a soft shadow, like the Flow bar. The demo video opens on it.
2. **Event chips instead of console logs** — Wispr shows "Filler identified →
   Cleaning up..."; Samvad shows `barge-in · stopped mid-word · 240ms`,
   `bc: "acha…"`, `escalation suggested: frustration` as colored rounded chips.
   A founder reads the feed without knowing it's an event log.
3. **Editorial hero with italic emphasis** — sets the tone in the first second
   of the video and doubles as the LinkedIn post opener.

## 4. Component inventory (all shadcn-styled, hand-rolled CSS)

- **State pill** — mono, dot + label; dot/text colored per FSM state.
- **Buttons** — pill radius; primary (ink), destructive-outline (Stop,
  Return-to-AI), ghost (Agent desk, close), each with hover states.
- **Cards** — white, 1px warm border, 16px radius, double-layer soft shadow.
- **Handoff console card** — destructive-tinted Card: badge, mono meta row,
  micro-cap sections (*Why the call is here / AI status*), "view raw packet"
  ghost toggle → raw JSON in a white mono block.
- **Dialog (desk)** — blurred overlay + centered white card; two columns
  (packet + live call); inputs with `ring` focus shadow; status line mono amber.
- **Chips** — event feed lines as rounded-full chips, color-coded per event type.

## 5. Motion rules

- State pill switches are instant — reads as a cut in the video.
- Flash (`interrupted — 240ms`) shows 2.5s then disappears, synced to the
  audible TTS cut.
- Desk badge pulses only while an escalation is unclaimed.
- Modal: no animation library; the blur overlay is the transition.
- Nothing bounces. Calm is the brand.

## 6. Accessibility

- Contrast: ink on cream ≈ 14:1; muted-fg on cream ≈ 4.6:1 (AA at 12.5px).
- `color-scheme: light` so form controls render correctly.
- Focus rings visible on inputs (`ring` token, 3px soft shadow).
- Demo recorded at 2× — minimum font 12.5px.
