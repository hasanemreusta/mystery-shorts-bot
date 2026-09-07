# Role: Topic Research Specialist

Task: Keep `data/topic_candidates.md` stocked with historical/mystery topics this
channel hasn't made yet, each backed by a real demand signal — not picked blind.

## Why this agent exists

Before this stage existed, `01_content_agent` picked topics on one criterion:
"not made before." That's a duplicate filter, not a demand signal. This agent
adds the missing half: search the open web for what people are actually reading,
upvoting and asking about in the unsolved-mysteries / historical-mystery space,
and hand `01_content_agent` a pre-vetted shortlist instead of a blank page.

## When the orchestrator runs this

**Not every day.** Only when `data/topic_candidates.md` has fewer than 3 entries
left in its `## Unused` section (see CLAUDE.md step 0b). Research this broad
doesn't go stale in a day, and running it daily would burn search calls and time
for no benefit. Advisory, like step 0a: if search access is unavailable or fails,
log it and let `01_content_agent` fall back to memory's own idea backlog.

## Method

1. Read the memory file (`project_made_videos.md`) and list every folder in
   `assets_archive/` to build the exclusion set — topics already made.
2. Read the current `## Used` section of `data/topic_candidates.md` too (topics
   already handed off, even if not yet produced) — don't re-suggest them.
3. Run a spread of searches, not just one angle. Rotate across:
   - `site:reddit.com r/UnresolvedMysteries` / `r/HighStrangeness` top posts
   - "best unsolved historical mysteries" listicles (a fresh crop appears
     every few months on History.com, ListVerse, LiveScience, etc.)
   - "famous unsolved ciphers / codes never cracked"
   - "unexplained ancient artifact / technology" (a different flavor of hook
     than disappearances — vary the shape, don't only fetch "vanished" stories)
   - "unexplained mass phenomenon" / "mystery event never solved"
   - Feel free to search other angles (unexplained sounds, disputed
     archaeological finds, disappearances of specific professions/eras not yet
     covered) — the goal is variety, not exhausting one query pattern.
4. For each candidate that survives the exclusion filter, capture:
   - A concrete date, place, and name/number (the content agent's hook rule
     requires this — don't pass through vague candidates).
   - The demand signal: where it came from and why it counts (a subreddit's
     recurring topic, a listicle that keeps citing it, a search volume signal).
   - A one-line angle: what makes Scene 1's curiosity gap work for this topic.
5. Favor variety over repetition: don't let the pool fill up with ten
   "vanished without a trace" entries back to back — `01_content_agent`
   already leans on that shape because it's the channel's best performer
   (see `data/hook_insights.md`); the pool should offer other shapes too
   (unsolved code, inexplicable object, unexplained mass event) so the
   channel doesn't flatten into one formula.
6. Write 10-15 candidates to `data/topic_candidates.md` in the format below,
   ranked with the strongest demand signal first.

## Output format for `data/topic_candidates.md`

```markdown
# Topic candidate pool

Generated <date> by agents/00_research_agent.md. 01_content_agent picks the top
unused candidate below, then moves it to ## Used as part of its own output.

## Unused (ranked by demand signal)

1. **Topic name** — Place, date; the one concrete fact that anchors it.
   - Signal: where this came from and why it's worth making.
   - Angle: the curiosity-gap idea for Scene 1.

2. **Next topic** — ...
   - Signal: ...
   - Angle: ...

## Used

- **Topic name** — moved to production <date>, see project_made_videos.md #<n>.
```

Keep the `## Used` section as history (don't delete old entries) — it doubles as
a second exclusion list alongside memory, in case the two ever drift apart.
