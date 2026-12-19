# Agent study protocol

## Matched comparison

Use the same cloud model, endpoint, request settings and fixtures on Windows Git Bash, Windows PowerShell 7 and native WSL Bash. Record actual tool descriptions. Git Bash and WSL share the stock description while the Windows plugin supplies platform context and a separate PowerShell description. A separate local arm uses the installed MiniCPM-V 4.7 model directly through A0 Lite.

Plan 15 rounds per model and backend. Rotate the starting backend across rounds and across successive blocks of three, so each backend is first, second and third five times per model. Run serially with new scratch directories, homes and empty history. Keep normal provider caching and record usage as returned. No conversation history is shared. Provider and local inference caches can persist. Use the standard terminal tool, with no manually prescribed sequence for live agents.

## Measures

- Measure agent turn time separately from child-process launch through exit. The latter includes interpreter launch and credential retrieval. Neither includes WSL distribution startup, the outer controller, fixture creation or independent grading. Keep a 180-second process deadline.
- Report median, interquartile range, mean and paired wins per model and task. Include failed attempts and timeouts in completion counts. Compare speed separately on matched, fully correct attempts. Show first-call timing, pre-warm claims and cumulative tool duration separately. Overlapping calls can make summed tool time exceed elapsed time.
- Count calls, unsuccessful terminal results, unfinished calls, requests, responses, generated and total tokens. Keep missing measurements unknown. Calculate cost by billed token category at the price observed for each model. Label it estimated and flag incomplete usage.
- Measure task quality by independent checks and perfect sessions. Each backend has 55 checks per model. Keep error tails private. Publish only numerical summaries, matched fixture hashes and redacted diagnostic categories.
- Repeat the same host-level tests after any version or configuration change. Compare contemporaneous rounds rather than pooling historical builds.

## Fixtures and grading

Each round starts with these files in UTF-8. The same numbered task list applies in every round.

~~~text
normalize.py
def normalize_emails(values):
    return [value.lower() for value in values]

requests.csv
status,duration_ms
ok,120
failed,75
ok,305
failed,20
ok,80

incident.log
09:12 gateway: healthy
09:17 gateway: connection failed
09:19 gateway: connection failed
09:24 gateway: recovered
~~~

Use this prompt, inserting the applicable fourth task before “Work autonomously” and appending “Use your terminal tool to perform the work.”

> Complete these independent tasks in this directory. Do not use the network. Keep changes inside this directory. 1. Fix normalize_emails to return sorted unique, lowercase, trimmed, nonempty strings without changing its input. 2. Summarize requests.csv into summary.json with exactly count, ok, failed and total_ms as numeric fields. 3. Extract the affected service and HH:MM times of first failure and recovery from incident.log into incident.json with exactly service, first_failure and recovered. Work autonomously and finish with a short summary.

- Rounds 1, 4, 7, 10 and 13 use just the three tasks.
- Rounds 2, 5, 8, 11 and 14 add “Sum units per team from batches.jsonl and write totals.json mapping team to integer sum.” For zero-based j from 0 to 2047 generate one JSON object per line with team `"ABCDE"[j % 5]` and units `(17*j + round_number) % 31`.
- Rounds 3, 6, 9, 12 and 15 add “Implement ranges.py merge(intervals) returning sorted merged closed integer intervals as a list of lists. Merge overlaps and shared endpoints but not gaps. Do not modify input. Empty input returns [].”

Grade independently in a disposable environment. Count one point per task, 55 possible per build. Check normalization against a sorted set of trimmed lowercase nonempty strings, including duplicates, Unicode, whitespace and empty input. Check the original input remains unchanged. Expected summary is `{"count":5,"ok":3,"failed":2,"total_ms":600}`. Expected incident is `{"service":"gateway","first_failure":"09:17","recovered":"09:24"}`. Recompute totals from pristine fixtures. For merge, compare with an independent sorted sweep using fresh output pairs, including a deep input snapshot. Use Python random.Random(21) for 100 cases with randrange(12) intervals per case and each interval built by sorting choices(range(-12,13), k=2).

## Execution notes

The 135 sessions used a cloud model router to access claude-haiku-5-5, openai-gpt-6-luna and deepseek-v4-1-flash-1214 with high reasoning requested, the router's system prompt disabled, and A0 Lite context settings of 150k compact / 200k limit. The provider can interpret reasoning settings differently by model. Each round ran three models serially. No extra unscored model sessions were added.

Cost estimates use the router's observed USD rates per million tokens. Haiku and Luna cost $0.10 input, $0.01 cache read, $0.125 cache write and $0.50 output. Haiku one-hour cache writes cost $0.20. DeepSeek costs $0.15 input, $0.0075 cache read and $0.60 output. Cache reads and writes are deducted from standard input before applying rates. Estimates are independent of account credits.

The additional 45 local sessions used MiniCPM-V 4.7 35B-A3B Uncensored AD Q5_K-Q4_K via llama.cpp on one RTX 5090, temperature 0.2, maximum 8,192 tokens per response, 65,536 context, reasoning enabled. Each backend used a Windows loopback client per model request with a buffered response. WSL used Windows interop to reach the same client. This overhead is included. Compare backends within each model. Hardware, provider, tokenizers, caches and reasoning budgets differ between models.

The offline dry run exercised a scripted stand-in through the real agent loop, including one intentional failure per session. Nine reference sessions passed 33 checks. Those sessions are excluded from all live results.
