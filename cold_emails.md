# Samvad — Cold Email Drafts (with live hiring intel, Dec 2 2026)

**Your shareable assets:**
- Live app: `https://stratiform-jackeline-complicative.ngrok-free.dev/?token=<token>` (→ `samvad.onrender.com` after the Render deploy)
- Demo video: `samples/samvad_demo_en.mp4` (28s, English, captions)
- Repo (private for now; make public when ready — it's the artifact)

**Send from:** sohamr424@gmail.com · **Send Tue–Thu, 9:30–11:30 AM IST** · **One follow-up after 5–7 days, then stop.**

---

## 1. Bolna (YC F25) — 9 open roles incl. AI Solutions Engineer
**To:** founders (Prateek Sachan / Maitreya Wagh) — find emails via their LinkedIn or prateek@bolna.ai pattern; CC careers if bounced
**Subject:** The turn-taking layer your voice agents are missing (built + measured)

> Hi Prateek and Maitreya,
>
> I built Samvad — an open, measured conversation-dynamics layer for voice agents: a turn-taking FSM, barge-in that stops mid-word in ~300ms and then *judges* the interruption semantically (resume vs redirect vs stop), content-aware backchannels ("acha…") that never overlap the caller, and a structured escalation handoff packet so humans start with full context — the 18% of calls your Futwork case study says escalate today.
>
> Every millisecond is logged and published (p50/p95 in the README): [live app] · [28s demo video] · [repo]
>
> I noticed you have an AI Solutions Engineer role open. I'd love to contribute the dynamics layer to Bolna's stack — or talk about the role. 15 minutes this week?

*Why this works: names their own case-study number, offers the layer they publicly lack, ties to a live role.*

---

## 2. Smallest.ai — hiring, "applications by invitation only", "no resume — show us what you've built"
**To:** Sudarshan Kamath (CEO) / careers — LinkedIn post says show, don't tell
**Subject:** You said show, not tell — here's what I built (voice-agent dynamics, measured)

> Hi Sudarshan,
>
> Your LinkedIn post said you don't need resumes — you need something built. So: Samvad, a voice-agent framework with turn-taking, barge-in (~300ms mid-word stop), backchanneling tuned for Hinglish, and structured human handoff. Every hop measured and published.
>
> I also read your engineering-page honesty about reliability: SLOs that don't exist, health checks that lie. My README has the same obsession — latency waterfalls per hop, p50/p95, a 36-test suite including a full human-takeover saga.
>
> [live app] · [repo] · [28s video]
>
> I'm a final-year CS student at VIT. If this is worth an invitation to your application flow, I'd love the intro call with Rhea.

*Why this works: answers their hiring post in its own language; the "invitation only" gate is earned by the artifact, not the request.*

---

## 3. Composio — 29 open roles incl. Bengaluru MTS (Applied AI) + internships
**To:** Soham Ganatra (CEO) — karan@composio.dev pattern works per their docs
**Subject:** Agent tool-calling needs evals — I built the harness muscle (plus a Bengaluru MTS ask)

> Hi Soham (from one Soham to another),
>
> I've been building Samvad — a voice-agent framework where tool-calling quality is the whole game: LLM streams with tool rounds, per-hop eval logging, p50/p95 metrics published in the README, and a 36-test integration suite that caught a real concurrency bug in a human-takeover flow.
>
> That's the muscle your Forward Deployed and Applied AI roles describe — evals, tool surfaces, honest observability. I'm a final-year CS student at VIT, graduating May 2027.
>
> [live app] · [repo] · [video]
>
> Two asks: (1) the Bengaluru MTS–Applied AI role or a Winter 2027 internship, (2) 15 minutes of your time. Either would make my month.

*Why this works: mirrors their JD language (evals, tool surfaces), uses the shared-name hook, asks for both role and time.*

---

## 4. Keploy — burst hiring (SDE-1/2, interns); 20k★ OSS, 789 open issues
**To:** Neha Gupta (Founder)
**Subject:** A Go/voice project + a Keploy contribution plan (before you ask me to commit)

> Hi Neha,
>
> Keploy's "record production traffic, replay as tests" idea is the same instinct behind my project Samvad — except mine records a *conversation* and replays it as measurable behavior (turn-taking FSM, barge-in judged semantically after the stop, all metrics logged). 36 tests, including a full human-takeover integration saga: [repo]
>
> My Go credentials: a real-time transport API in Go (Gin + Postgres + Redis + WebSockets) built for a research lab, plus an integration-test discipline that's caught production crashes pre-release.
>
> I saw SDE-1/intern roles open in bursts. Before the next one: point me at 2–3 good-first-issues in the repo and I'll send PRs this month — then we'll both know if the interview is a formality.

*Why this works: offers contribution-first (their culture), shows Go, doesn't ask for a role upfront.*

---

## 5. Last9 — senior-leaning hiring; observability is their language
**To:** Apurva Chaudhary (co-founder) or careers
**Subject:** I instrumented my voice agent the way Last9 would want everyone to

> Hi Apurva,
>
> Quick confession: my voice-agent project logs every hop — ASR, tool calls, LLM tokens, TTS first-byte, barge-in latency — because I couldn't debug it otherwise. Then I built the p50/p95 reporting on top, and my README leads with the numbers.
>
> That instinct is why Last9's "observability for AI-native teams" resonates. I'm a final-year CS student at VIT (Go + Postgres + Redis background), graduating May 2027, looking for an internship or a conversation.
>
> [live app] · [repo] · [28s video]
>
> If there's an intern-sized hole on the team, I'd love to fill it. If not — the instrumentation playbook in my repo might still be worth 4 minutes.

*Why this works: leads with their worldview, honest about seniority mismatch, offers value regardless.*

---

## 6. Wobot.ai — actively hiring: Backend (Golang), CV Engineer, Testing Engineer
**To:** hiring@wobot.ai + their LinkedIn careers poster
**Subject:** Golang backend + a phone-call pipeline with 100ms frame discipline (applied to your CV stack)

> Hi Wobot team,
>
> Your open Backend Developer (Golang) role matches what I've already shipped: a Go (Gin) real-time transport API — Postgres schema, JWT auth, WebSocket streaming, Redis caching — built for a research lab's public-transport tracking system.
>
> I also just built Samvad: a voice-agent pipeline with 100ms audio frames over WebSockets, PyTorch background, and an integration test suite that runs a full human-takeover saga. Video analytics is the same problem: strict frame discipline, low latency, alerts that mean something.
>
> [live app] · [repo] · [video]
>
> I'm a final-year CS student at VIT. If the hackathon-for-interns route is open, I'd love in — or for the backend role itself.

*Why this works: maps Golang role requirements 1:1, references their intern hackathon (a real channel we found), honest student framing.*

---

## 7. CureSkin — backend/frontend roles seen Nov 25 (re-verify current)
**To:** careers/hiring poster
**Subject:** Skin-lesion classification ML + production backend habits (from a VIT final-year)

> Hi CureSkin team,
>
> My most recent ML project is skin-lesion classification on ISIC/HAM10000 (PyTorch, SqueezeNet, MCC/ROC-AUC evaluated) — your product domain, built before I ever saw your job posts.
>
> Around it: production habits — a voice-agent backend with JWT auth, Redis, WebSockets, 36-test suite. I'm a final-year CS student at VIT, available Jan 2027 for a full-time internship.
>
> [ML project + repo] · [live app]
>
> Would the team have an intern or junior opening where imaging + backend meet?

*Why this works: leads with domain-matched ML, then shows engineering discipline.*

---

## 8. Hashnode — quiet on hiring; play the content angle
**To:** Team Hashnode (or don't email — post instead)
**Subject:** Not a job pitch: a build log your readers will hit
**Body (or as a Hashnode post draft):**

> I spent 3 weeks building Samvad — a voice agent where the hard parts are conversational: barge-in judged semantically, backchannels in Hinglish, human handoff with context. Every hop measured; latency waterfalls published.
>
> Three things I learned writing it: (1) Bing serves Chinese SERPs to headless browsers, (2) mu-law transcoding is where telephony latency hides, (3) an integration test that runs a full human-takeover saga catches bugs no unit test can.
>
> Full build log: [repo] · [live app] · [video]

*Why this works: Hashnode's hiring is quiet — the play is becoming a voice their community reads. The post IS the application.*

---

## Follow-up template (day 6, one line)

> Circling this once — the live app and the measured numbers are one click away: [link]. Happy to walk anyone on the team through it in 10 minutes.

## Ordering & cadence
1. **Composio** (Bengaluru role + internships, founder-shares-name hook)
2. **Smallest** (their hiring post literally asks for this)
3. **Bolna** (9 roles, dynamics gap)
4. **Wobot** (Golang role live)
5. **Keploy** (offer PRs first)
6. **Last9** · **CureSkin** · **Hashnode** (post-as-application)
