# Project Plan

A multi-agent build runner for developers that makes goal decomposition and the
context each agent receives explicit, inspectable, and editable. You steer the
build at the structure level, and the system keeps every agent's context clean
instead of pouring everything into everything.

## North star

Prove that explicit, curated context between subagents beats dumping, then wrap
the thinnest possible product around that proof. Everything below is staged so
the whole thing can be killed after about a week if the bet is false, and real
time only goes in once it holds.

## The one bet, and the kill condition

The product rests on a single empirical claim: a subagent given a scoped,
curated context bundle produces better output for fewer tokens than the same
subagent handed the raw upstream transcript and whole files.

If that is false, there is no moat, because then Claude Code Agent Teams already
does enough and this is just a prettier UI. So the first phase is not "build
v0," it is "run the experiment that decides whether to continue."

## What this is, and what it is not

It is a transparency and control layer over agentic building, aimed at people who
code and want to delegate without losing the plot. Goal to subgoals to plan to
implement, with the user seeing what each agent thinks it is doing and approving
at checkpoints.

It is not an idea-to-app factory for non-technical people. That is Lovable, Bolt,
v0, Replit Agent, the most crowded space in AI right now. The edge here is
legibility and steering, which is useless to someone who cannot read what the
agents are doing. Pick the builder audience and do not drift back toward the
black-box-for-everyone version, because that throws away the reason to use this.

## The honest framing of the time saving

The belief to bet against is "Quarry and Engel took two months, with this they
take two days." They did not take two months because of typing speed. They took
two months because of the parts an agent does not compress: deciding what to
build, what to cut, what "good" looks like, and debugging the 20 percent agents
get wrong. Agents collapse the typing, which was never the bottleneck. The
product should compress the structure and coordination work, not pretend judgment
disappears.

## Architecture, locked before any code

Three pieces.

1. Goal tree as a DAG. A planner pass turns the prompt into a graph of goal,
   subgoals, and dependencies. Research before plan before implement is a
   directed graph, not a flat list.

2. Typed handoffs, the core mechanism. Each subgoal declares a typed output
   schema. Each dependency edge declares which fields flow to which downstream
   consumer. Context flow becomes a data contract you can read off the graph,
   not a hidden routing decision. This is cheaper and more reliable than a
   separate LLM curation pass per edge, and it is literally the thesis: context
   flow made explicit.

3. Two human gates. Gate 1 lets you edit the tree before anything runs. Gate 2
   lets you approve, redirect, or kill before the expensive and destructive
   implementation step. This turns "need human intervention" from a failure into
   a feature.

### Interview mode: completing the goal before planning

Most prompts are missing context the model needs and quietly guesses at. Instead
of guessing, the system interviews the user first. Each goal type has a set of
required fields (a GoalSpec). The interviewer checks the raw prompt against that
schema, then asks only about the gaps that would actually change the plan, ranked
by impact. A security goal, for example, needs the target codebase, what "public"
means here, the things that must not break, and what "done" looks like.

Rules that keep it from becoming a nag:

- Cap it. A handful of questions, not an interrogation. Stop when the required
  fields are filled or the user says go.
- Offer choices, not blank boxes. Suggest likely answers as tappable options so
  the user picks instead of types. Lower friction, faster completion.
- Rank by impact. Ask the question that would most change the decomposition
  first, so even if the user bails early you captured the context that mattered.
- Output a structured GoalSpec, then hand that to the planner. The interview does
  not replace Gate 1, it feeds it.

This is the user-facing version of the whole thesis: good context in, good output
out. It is also where bad goals get caught earliest, before a single agent runs.

### Data objects

```python
from dataclasses import dataclass

@dataclass
class GoalField:
    name: str
    value: str | None
    required: bool
    confidence: float              # how sure we are we understood this field

@dataclass
class GoalSpec:
    raw_prompt: str
    fields: list[GoalField]        # required slots for this goal type
    complete: bool                 # all required filled, or user said go

@dataclass
class ContextBundle:
    task: str                      # the scoped subgoal, not the whole goal
    code_context: list[str]        # specific files or symbols, not the repo
    upstream_findings: list[str]   # selected output fields from dependencies
    constraints: list[str]         # invariants this agent must not break

@dataclass
class Subgoal:
    id: str
    description: str
    depends_on: list[str]          # makes the tree a DAG
    agent_type: str                # also selects the model for this node
    context: ContextBundle
    output: str | None
```

### Orchestrator loop

Topologically sort the DAG. For each ready subgoal, assemble its ContextBundle
from its own task, scoped code references, the selected output fields of its
completed dependencies, and its constraints. Run the agent through the Claude
Agent SDK. Validate its output against the declared schema. Store it, mark
complete, unblock dependents. Gates pause the loop. Independent subgoals run
concurrently later, not in v0.

### The invariant to hold

A subagent never sees another agent's raw output, only curated findings selected
by the edge. The moment this invariant breaks, you get the scattered noise and
the token bonfire. Holding it is the engineering.

### Capture

Programmatic in-process SDK hooks, not filesystem hooks, so token counts and
timing per agent land in your own store. SQLite for run logs and token
accounting. That is the whole backend for a long time.

## Phase 0: the experiment (about a week, no UI, go or no-go)

The only phase being committed to right now.

Build the minimum to run one goal end to end: hand-write the goal tree as JSON
for the Engel security pass, build the ContextBundle assembly, build the
schema-and-edge handoff, run the subagents, log everything.

Then run a three-arm comparison, because two arms cannot tell you what failed:

- Arm A, dump: each subagent gets the full upstream transcript plus whole
  relevant files.
- Arm B, auto-curated: the product. Each subagent gets only the bundle the edges
  select.
- Arm C, hand-curated by you: the ceiling. You pick the context manually.

Run each arm on 5 or 6 tasks of varying shape (security pass, add-feature,
refactor, test-writing), 3 runs per arm per task to estimate variance. That is
roughly 90 runs, scriptable overnight.

Metrics per run: input tokens, output tokens, dollar cost from token counts,
wall-clock, and a quality score from a fixed checklist written up front per task
(8 to 12 binary items, for example: found the leaked keys, added rate limiting,
parametrized queries, did not break existing tests). Count the curation passes'
own token cost against Arm B. That is the honest number.

How to read it:

- B near C and well above A on cost at equal quality: product exists, build it.
- C beats A but B does not: mechanism works, curator is bad, fixable, keep going.
- C does not beat A: premise is dead, stop. One week spent, not two months.

## Phase 1: make it run itself (1 to 2 weeks, terminal only)

Only if Phase 0 passes. Add interview mode at the front: it reads the raw prompt,
finds the missing required fields, and asks the user to fill them, so the goal is
complete before anything is planned. Then add the planner pass that turns the
completed GoalSpec into the goal-tree DAG, so JSON is no longer hand-written. Add
Gate 1 (edit the tree before any run) and Gate 2 (approve before implementation)
as terminal prompts.
Wire SDK hooks to emit live events to the console. End state: type a goal, drive
a real build from the terminal with two human checkpoints. Useful to you
personally, which is the bar for v1.

## Phase 2: the UI, last on purpose (2 to 3 weeks)

FastAPI backend serving run state, Server-Sent Events for the live event stream.
React plus Vite plus TypeScript frontend showing the live goal tree, planned
versus actual, drift flags, and the two gates as buttons. First version another
person could touch. Built last because a pretty wrapper around an unproven core
is the trap that ate the earlier visualizer ideas.

## Tech stack

Core decision: the core runs in Python. The only TypeScript is the Phase 2
frontend. Reason: Phase 0 is token accounting, variance, and a quality checklist,
which lives in pandas, and the typed-handoff mechanism is Pydantic by definition.

Phase 0:
- Python 3.12+, uv for env and deps.
- Claude Agent SDK (Python), programmatic in-process hooks. Confirm the current
  package string at install time.
- Pydantic v2 for ContextBundle, Subgoal, and per-subgoal output schemas. Load
  bearing, not incidental.
- No database. Append run records to JSONL, read with pandas.
- Token and cost from the SDK usage fields (AssistantMessage.usage,
  ResultMessage), not a separate counter. No tiktoken.
- pandas plus matplotlib for the three-arm comparison.

Phase 1:
- graphlib.TopologicalSorter from the stdlib for the DAG. No networkx, no graph
  database.
- asyncio for concurrent independent subgoals.
- SQLite via SQLModel, which reuses the Pydantic models and carries into FastAPI.
- Typer for the CLI, Rich for the live tree and gate prompts.

Phase 2:
- FastAPI backend, Server-Sent Events for the live stream. SSE over WebSockets:
  the traffic is mostly one-directional, gates are occasional POSTs.
- React plus Vite plus TypeScript. Not Next.js: no SSR, routing, or SEO need.
- @xyflow/react (React Flow) for the goal tree.
- TanStack Query for server state, native EventSource for SSE, Tailwind for
  styling. Zustand only if local UI state actually gets messy.

Model strategy:
- Mix models by agent type. Interview, curation, and research on Haiku,
  implementation and planning on Sonnet, Opus only for the hardest implementation
  steps. The curation passes cost tokens, and the bet is that they net-save, so
  run them cheap. Configurable per node via Subgoal.agent_type.

## What to deliberately not build

- No vector DB, no ChromaDB. Context flows through typed handoffs, not semantic
  retrieval. A vector store reintroduces the noisy context this exists to kill.
- No LangChain or LangGraph. Already on Anthropic's harness. An orchestration
  framework on top buries the control being exposed.
- No Postgres, Redis, or task queue until more than one user.
- No auth, no cloud, no hosting until someone other than you runs it locally and
  wants more.
- No skill visualizer. Onboarding candy, low leverage, build only if real users
  ask.
- No parallel-execution scaling or agent-type library until the core is proven.

## Traps to design against, not discover

- Over-curation starves a downstream agent. Fix with a controlled "request more
  context" escalation, never an upfront dump.
- Bad decomposition poisons everything below it. That is why Gate 1 is human.
- Drift detection is inference and will false-positive. Keep it advisory, never
  auto-blocking.
- Do not act as the curator in Arm B, or you measure your own judgment instead of
  the system. That is the entire reason Arm C exists.

## The through-line

Pydantic and the Agent SDK are the spine across all three phases. SQLite,
FastAPI, and React show up only when state and other humans do. Every "no" above
exists to stop Phase 1 energy going into things that only matter at Phase 4. The
sequence is the deliverable: Phase 0 is a one-week experiment with a real kill
switch, and the numbers from those 90 runs decide whether the product is real.