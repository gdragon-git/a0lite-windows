# A0 Lite on Windows and WSL2

**A0 Lite 0.16.0 · Native Windows 0.2.6 · 180 agent sessions · 4 models · 3 terminal backends**

Each model attempted the same 15 rounds per backend. Independent graders checked file contents, transformations and edge cases. Compare latency alongside completion. An early failure can look fast.

[Download the standalone HTML report](Terminal-study-026.html) · [Method and fixtures](PROTOCOL.md) · [Session data](agent-rounds.csv)

## Highlights

**Cloud models** · All 135 sessions passed all 495 task checks. The estimated cost of the 691 requests was $0.2433. WSL had the lowest median session time for Luna and DeepSeek. Git Bash led Haiku by 0.13 s. Each result is descriptive, with only 15 rounds per model and backend.

**Local MiniCPM-V 4.7** · 29/45 perfect sessions and 143/165 checks passed. MiniCPM passed 29 of the 30 base and totals sessions. It missed the interval merge in all 15 attempts across all three backends. The local runs used a single RTX 5090. They are reported separately because their inference settings and transport differ from those of the cloud runs.

**Shell replay** · With no model in the loop, Git Bash completed ten calls in 106.8 ms at the median against WSL’s 564.3 ms. That advantage did not translate into a consistent end-to-end lead.

### Cloud totals across the three models

| Backend | Perfect | Median s | Tokens | Generated | Failed calls | Est. USD |
|---|---:|---:|---:|---:|---:|---:|
| Git Bash | 45/45 | 12.36 | 550,525 | 86,350 | 5/193 | $0.08109 |
| PowerShell 7 | 45/45 | 14.62 | 585,987 | 92,088 | 6/194 | $0.08899 |
| WSL Bash | 45/45 | 11.69 | 496,161 | 78,025 | 1/171 | $0.07327 |

WSL won 25 of 45 matched sessions against Git Bash and 38 of 45 against PowerShell. Git Bash used 11.0% more total tokens than WSL and cost about 10.7% more. Each backend has the same model mix. The token counts above sum provider-reported units across different tokenizers. Use the model-level tables for direct comparisons.

## Task completion and speed

![Agent latency](latency.svg)

| Model | Backend | Checks | Perfect | Median s (IQR) | Mean s | Wins vs WSL | Failed calls |
|---|---|---:|---:|---:|---:|---:|---:|
| Haiku 5.5 | Git Bash | 55/55 | 15/15 | 12.4 (10.1–16.7) | 17.53 | 6/15 | 1/62 |
| Haiku 5.5 | PowerShell 7 | 55/55 | 15/15 | 14.4 (11.5–15.7) | 13.91 | 2/15 | 1/64 |
| Haiku 5.5 | WSL Bash | 55/55 | 15/15 | 12.5 (9.4–13.6) | 11.52 | — | 0/50 |
| GPT-6 Luna | Git Bash | 55/55 | 15/15 | 14.5 (11.3–17.8) | 15.64 | 8/15 | 3/71 |
| GPT-6 Luna | PowerShell 7 | 55/55 | 15/15 | 15.5 (14.0–16.3) | 19.10 | 4/15 | 2/61 |
| GPT-6 Luna | WSL Bash | 55/55 | 15/15 | 13.6 (11.9–15.6) | 23.70 | — | 0/61 |
| DeepSeek V4.1 Flash 1214 | Git Bash | 55/55 | 15/15 | 12.3 (10.1–13.8) | 12.46 | 6/15 | 1/60 |
| DeepSeek V4.1 Flash 1214 | PowerShell 7 | 55/55 | 15/15 | 14.1 (11.0–18.7) | 14.70 | 1/15 | 3/69 |
| DeepSeek V4.1 Flash 1214 | WSL Bash | 55/55 | 15/15 | 9.5 (8.3–11.4) | 10.22 | — | 1/60 |
| MiniCPM-V 4.7 | Git Bash | 48/55 | 10/15 | 9.3 (7.7–9.8) | 8.90 | 5/9 | 0/198 |
| MiniCPM-V 4.7 | PowerShell 7 | 49/55 | 10/15 | 8.6 (8.0–10.6) | 9.52 | 3/9 | 2/205 |
| MiniCPM-V 4.7 | WSL Bash | 46/55 | 9/15 | 9.0 (8.6–9.5) | 9.16 | — | 0/192 |

Wins count matched rounds in which both backends passed every check and exited normally. The time columns include all attempts. IQR shows the middle 50% of observations. Failed tool calls can be recovered within a session.

![Matched ratios](matched.svg)

## Where the time went

The terminal columns sum recorded tool durations, which can overlap. Pending means the tool returned before a final exit status. A later call can recover the result. Pre-warm claims count sessions that used a prepared shell. WSL starts its stock terminal on demand.

| Model | Backend | Median agent turn | Tool sum | Pending | Longest session | Warm claims |
|---|---|---:|---:|---:|---:|---:|
| Haiku 5.5 | Git Bash | 12.08 s | 65.83 s | 2 | 81.38 s | 15/15 |
| Haiku 5.5 | PowerShell 7 | 14.13 s | 6.64 s | 0 | 18.01 s | 15/15 |
| Haiku 5.5 | WSL Bash | 12.10 s | 3.52 s | 0 | 14.25 s | — |
| GPT-6 Luna | Git Bash | 14.20 s | 6.69 s | 0 | 27.25 s | 15/15 |
| GPT-6 Luna | PowerShell 7 | 15.22 s | 6.46 s | 0 | 75.78 s | 15/15 |
| GPT-6 Luna | WSL Bash | 13.24 s | 4.03 s | 0 | 153.80 s | — |
| DeepSeek V4.1 Flash 1214 | Git Bash | 11.98 s | 4.92 s | 0 | 26.45 s | 15/15 |
| DeepSeek V4.1 Flash 1214 | PowerShell 7 | 13.88 s | 6.95 s | 0 | 23.13 s | 15/15 |
| DeepSeek V4.1 Flash 1214 | WSL Bash | 9.15 s | 4.03 s | 0 | 16.41 s | — |
| MiniCPM-V 4.7 | Git Bash | 9.09 s | 8.79 s | 0 | 11.76 s | 15/15 |
| MiniCPM-V 4.7 | PowerShell 7 | 8.33 s | 15.15 s | 0 | 15.36 s | 15/15 |
| MiniCPM-V 4.7 | WSL Bash | 8.81 s | 20.89 s | 0 | 12.80 s | — |

Two interval sessions show why the mean and median tell different stories. Haiku on Git Bash took 81.38 s, including two calls that returned pending at roughly 30 s each. Luna on WSL took 153.80 s, with just 0.415 s of summed terminal time. Both passed. The remaining time includes inference, network and client work. These measurements cannot separate those causes.

## Task checks that did not pass

| Model | Backend | Round | Workload | Failed checks |
|---|---|---:|---|---|
| MiniCPM-V 4.7 | WSL Bash | 2 | totals | incident |
| MiniCPM-V 4.7 | WSL Bash | 3 | intervals | ranges |
| MiniCPM-V 4.7 | Git Bash | 3 | intervals | ranges |
| MiniCPM-V 4.7 | PowerShell 7 | 3 | intervals | ranges |
| MiniCPM-V 4.7 | Git Bash | 6 | intervals | ranges,incident |
| MiniCPM-V 4.7 | PowerShell 7 | 6 | intervals | ranges,summary |
| MiniCPM-V 4.7 | WSL Bash | 6 | intervals | ranges,summary |
| MiniCPM-V 4.7 | PowerShell 7 | 9 | intervals | ranges |
| MiniCPM-V 4.7 | WSL Bash | 9 | intervals | ranges |
| MiniCPM-V 4.7 | Git Bash | 9 | intervals | ranges,incident |
| MiniCPM-V 4.7 | WSL Bash | 12 | intervals | ranges,incident |
| MiniCPM-V 4.7 | Git Bash | 12 | intervals | ranges |
| MiniCPM-V 4.7 | PowerShell 7 | 12 | intervals | ranges |
| MiniCPM-V 4.7 | Git Bash | 15 | intervals | ranges |
| MiniCPM-V 4.7 | PowerShell 7 | 15 | intervals | ranges |
| MiniCPM-V 4.7 | WSL Bash | 15 | intervals | ranges,incident |

## Tokens and cost

![Completion tokens](tokens.svg)

| Model | Backend | Requests | Input | Cache reads | Generated | Total | Est. USD |
|---|---|---:|---:|---:|---:|---:|---:|
| Haiku 5.5 | Git Bash | 76 | 195,339 | 91,512 | 34,046 | 229,385 | $0.02971 |
| Haiku 5.5 | PowerShell 7 | 79 | 185,914 | 86,591 | 35,395 | 221,309 | $0.02974 |
| Haiku 5.5 | WSL Bash | 65 | 167,158 | 79,918 | 29,923 | 197,081 | $0.02585 |
| GPT-6 Luna | Git Bash | 86 | 137,528 | 70,022 | 28,622 | 166,150 | $0.02281 |
| GPT-6 Luna | PowerShell 7 | 76 | 113,387 | 51,898 | 28,345 | 141,732 | $0.02177 |
| GPT-6 Luna | WSL Bash | 76 | 124,012 | 53,427 | 28,475 | 152,487 | $0.02294 |
| DeepSeek V4.1 Flash 1214 | Git Bash | 74 | 131,308 | 37,376 | 23,682 | 154,990 | $0.02858 |
| DeepSeek V4.1 Flash 1214 | PowerShell 7 | 84 | 194,598 | 61,184 | 28,348 | 222,946 | $0.03748 |
| DeepSeek V4.1 Flash 1214 | WSL Bash | 75 | 126,966 | 44,544 | 19,627 | 146,593 | $0.02447 |
| MiniCPM-V 4.7 | Git Bash | 102 | 182,847 | 143,585 | 25,462 | 208,309 | Local |
| MiniCPM-V 4.7 | PowerShell 7 | 104 | 341,145 | 281,526 | 25,489 | 366,634 | Local |
| MiniCPM-V 4.7 | WSL Bash | 96 | 162,959 | 125,361 | 24,704 | 187,663 | Local |

![Estimated cloud cost](cost.svg)

Token totals use each provider’s tokenizer. Request and response counts matched with complete usage for 180/180 sessions. Totals include only reported usage. Local inference has no cloud API charge. GPU electricity and hardware costs were not measured.

## Study files

[Method and fixtures](PROTOCOL.md) · [Agent rounds](agent-rounds.csv) · [By workload](agent-summary.csv) · [Failed calls](failures.csv) · [Offline grader validation](harness-check.csv)

## Terminal replay

Git Bash finished all ten calls in **106.8 ms** at the median, 81.1% less elapsed time than WSL. All 450 command checks passed.

![Terminal replay medians](replay.svg)

Times in milliseconds show the median and interquartile range. Each column is calculated independently.

| Backend | First call | Calls 2–10 | All ten | Faster than WSL |
|---|---:|---:|---:|---:|
| Git Bash | 45.0 (44.0–55.8) | 55.8 (54.6–57.1) | 106.8 (99.1–115.0) | 15/15 |
| PowerShell 7 | 392.4 (388.7–402.2) | 230.6 (214.6–247.8) | 614.9 (607.9–648.5) | 0/15 |
| WSL Bash | 106.9 (106.5–107.1) | 457.3 (456.4–458.3) | 564.3 (563.4–565.4) | — |

The timer starts before shell creation and ends when the tenth result arrives through A0 Lite’s terminal tool. No model, first-turn pre-warming, WSL launch or shell teardown is timed. The ten operations cover directory lookup, variable state, arithmetic, file I/O, a native process, JSON and file existence.

## Output handling

![Output delivery medians](output.svg)

All 180 repeated-character payloads passed validation. Each cell shows median milliseconds across 15 samples in one warm shell per backend.

| Backend | 8 B | 16 KiB | 64 KiB | 256 KiB |
|---|---:|---:|---:|---:|
| Git Bash | 24.34 | 26.70 | 20.53 | 24.09 |
| PowerShell 7 | 13.52 | 12.72 | 13.07 | 19.73 |
| WSL Bash | 1.39 | 1.34 | 2.04 | 6.78 |

WSL delivered these payloads fastest. This separate test reads the WSL pseudo-terminal directly until its prompt and waits for the Windows backend’s idle signal. It includes payload generation and bypasses the usual model-facing output shortening. The two Bash shells use printf and tr, while PowerShell uses Console.WriteLine. These timings do not isolate pipe bandwidth. Stock A0 Lite polls for command completion at 50 ms intervals in the replay, which helps explain why the rankings differ.

## Environment

One Windows host, Python 3.13.17 and A0 Lite 0.16.0 in all three environments. Native Windows uses [plugin v0.2.6](https://github.com/gdragon-git/a0lite-windows/tree/v0.2.6) with Git for Windows 2.54.0 (Bash 5.3.9) or PowerShell 7.7.0. Ubuntu 24.04 under WSL2 runs unmodified A0 Lite with Bash 5.2.21. Scratch data stays on the native filesystem for each platform. Results apply to this configuration.

[Replay data](replay.csv) · [Output data](output.csv)
