# Business Problem Statement

## Problem
Engineering teams lose time and money when they fix the same incident more than once. A database migration locks production. A cache key change breaks checkout. A retry policy causes duplicate charges. The fix is known, but it lives in one engineer's memory or in a closed ticket. The next on-call engineer does not find it. The team repeats the fix, or worse, repeats the failed fix.

## Why it matters
- Mean time to recovery (MTTR) stays high because knowledge is not reusable.
- The same failed fix gets tried again in the same environment and version.
- Incident reports are not turned into verified, searchable memory.
- Generic chatbots give plausible answers that are not tied to the team's own history.

## Target users
- On-call engineers and site reliability engineers.
- Engineering managers who want fewer repeated incidents.
- Platform teams that maintain runbooks.

## Goal
Build an incident response agent that learns only from human-verified fixes, blocks fixes that already failed in the same environment and version, and proves the improvement with a controlled benchmark.