# Unique Selling Proposition

1. Memory is verified. A fix becomes memory only after a human confirms the real outcome. Unverified advice is never stored.
2. Failed fixes are blocked. A deterministic guardrail stops any recommendation that repeats a verified-failed fix in the same environment and major version.
3. Every claim is cited. The model must cite memory IDs. Citations are checked against the recalled evidence. Uncited IDs are removed.
4. Honesty is measured. A controlled benchmark compares the same model with and without memory. Results are saved as JSON. No number is typed by hand.
5. Memory is isolated. Demo, benchmark and test use separate Hindsight banks. Benchmark history never mixes with live feedback.
6. Works without memory. If Hindsight is down, analysis continues in degraded mode with a warning. The service does not fail.