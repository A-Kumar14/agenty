# 00 — Purpose and thesis

## The product (the end goal, not built yet)

An app that runs a team of AI agents to do coding work: break a goal into subgoals, spin
up an agent per piece, and let the user **watch and steer what each agent is doing and
what context each one is given.**

## The bet

> **Giving each agent a scoped, curated slice of context beats dumping the whole
> codebase/transcript at it — equal-or-better quality at lower token cost.**

This is not obvious, and that's the point. The naive intuition is "more context = safer,
fewer hallucinations." But dumping a whole codebase also **buries** the few relevant
lines in noise, which can make an agent *worse* and *more likely to invent things*. So
whether curation helps is a real, open empirical question.

## Why experiment before building

If the bet is false, the entire product premise is dead and no amount of nice UI saves
it. So the plan (`plan.md`) deliberately builds the **validation experiment first**,
before any product UI, to get a cheap go/no-go. Building the visualizer on an unproven
premise would be months of work aimed at the wrong thing.

## The three phases

1. **Phase 0 — does curation work at all?** Test with a *human* curating context.
   (Done. Answer: yes, 5/6 clean.)
2. **Phase 1 — can a machine curate?** Build a planner that produces the scoping
   automatically, measure it against the human baseline. (In progress. Milestone 1:
   quality reproduced, cost over-scoped — qualified pass.)
3. **Phase 2 — the product.** The visualizer/runner UI. (Not started.)

## What "quality" and "cost" mean here

- **Quality** = how many items of a frozen, hand-authored checklist an agent's output
  satisfies (real issues found, false alarms avoided), graded blind by a human.
- **Cost** = total tokens used (input + output across all agents), which is money and
  latency.

The bet is specifically **equal-or-better quality at lower cost**. Cost being lower
alone is almost tautological (less context in = fewer tokens); the whole test is whether
quality *holds* while cost drops.

## Why this is hard to measure honestly

A scoping failure and a genuine reasoning failure look **identical from outside**: a
confident, well-formed, wrong finding reads like a correct one until checked against
ground truth. So the experiment can only be trusted if the grading is blind, the answer
keys are frozen before results are seen, and "the output looks plausible" is never
treated as evidence. That discipline is the subject of [01-methodology.md](01-methodology.md).
