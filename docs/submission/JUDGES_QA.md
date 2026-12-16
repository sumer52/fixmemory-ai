# Judges' Questions and Answers

1. Q: What problem does this solve?
   A: Repeated incidents and retried failed fixes because knowledge is not reusable.

2. Q: How is this different from a chatbot?
   A: It recalls the team's own verified incidents, cites them, and blocks failed fixes.

3. Q: Where does memory come from?
   A: From human-verified feedback only. Unverified advice is never stored.

4. Q: What is the guardrail?
   A: Deterministic code that blocks a fix matching a verified-failed memory with exact compatibility.

5. Q: Can the model bypass the guardrail?
   A: No. The guardrail runs after the model and removes the fix.

6. Q: How do you avoid hallucinated citations?
   A: Citations are checked against recalled evidence IDs. Unknown IDs are removed.

7. Q: What Hindsight features do you use?
   A: Retain, Recall and Reflect, with separate banks.

8. Q: Why separate banks?
   A: To keep benchmark data out of live demo memory.

9. Q: How is memory retained?
   A: As one item per feedback record with a stable document ID and metadata.

10. Q: What happens if Hindsight is down?
    A: Analysis continues in degraded mode with memory_used=false and a warning.

11. Q: What happens if Groq fails?
    A: A safe 502 or 504 error is returned. No stack trace.

12. Q: How do you handle secrets?
    A: Redaction before storage and upstream calls. Keys stay in environment variables.

13. Q: Is there rate limiting?
    A: Yes, per client IP, except health checks.

14. Q: What database do you use?
    A: Supabase Postgres via REST, with SQLite fallback for local dev.

15. Q: How do you test?
    A: 95 automated tests, including 4 live tests against real services.

16. Q: What is the benchmark?
    A: Same model twice: with memory and without. Controlled comparison.

17. Q: What metrics do you measure?
    A: Root cause match, fix relevance, quality, forbidden-fix avoidance, grounding, memory hit rate, latency, tokens.

18. Q: Are the benchmark numbers real?
    A: Yes. They come from a real run saved to JSON. We report sample size and results as measured.

19. Q: What was the latest benchmark result?
    A: Sample size 2. Quality 0.875 both modes. Delta 0.0. Full 20-incident run is pending.

20. Q: Why only 2 incidents in the latest run?
    A: To limit cost. The system supports the full 20-incident run.

21. Q: How do you ensure evidence relevance?
    A: Recall returns ranked evidence with outcome and compatibility labels.

22. Q: How do you handle duplicate incidents?
    A: Not yet implemented. Marked as incomplete.

23. Q: Can memory be corrected?
    A: Not yet implemented. Marked as incomplete.

24. Q: What is the business model?
    A: SaaS per team, enterprise tier, usage-based add-ons.

25. Q: Who is the target user?
    A: On-call engineers, SREs and platform teams.

26. Q: How do you deploy?
    A: Render for backend and frontend, Supabase for database, Hindsight Cloud for memory.

27. Q: Is the code open?
    A: Repository is public on GitHub.

28. Q: What is the roadmap?
    A: Memory corrections, cross-session learning proof, duplicate detection, larger benchmark.

29. Q: How do you verify human outcomes?
    A: The API requires verified=true. Failed outcomes need a note.

30. Q: What is the key takeaway?
    A: Memory that is verified, cited and measured beats unverified advice.