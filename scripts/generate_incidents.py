"""Generate synthetic incident datasets for FixMemory AI.

Outputs two separate files in data/:
  - synthetic_incidents.json   : 24 history incidents (8 families x 3 variants)
                                 with a developer-verified success or failure.
  - evaluation_incidents.json  : 12 held-out evaluation incidents with keyword-group
                                 ground truth. Never seeded into memory.

All data is synthetic. Run from the repo root:
    python scripts/generate_incidents.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

FAMILIES = [
    {
        "family": "pg_pool_exhaustion",
        "category": "resource_exhaustion",
        "history": [
            {
                "service": "payments-api", "language": "JavaScript", "framework": "Express", "dependency": "pg",
                "version": "18.17.0", "environment": "production", "severity": "critical",
                "title": "Payments API timeouts after adding retry endpoint",
                "description": "After deploying the new retry endpoint, checkout calls fail with database timeouts under moderate load. p95 latency crossed 30 seconds and pods were restarted twice.",
                "error_logs": "Error: timeout exceeded when trying to connect\n    at Pool.connect (/app/node_modules/pg-pool/index.js:45:11)\n    at async query (/app/src/db.js:18:5)\n    at async retryCharge (/app/src/payments/retry.js:74:20)\nerror: connection terminated unexpectedly",
                "verified_outcome": "success",
                "verified_root_cause": "An error path in retryCharge returned before calling client.release(), so each failed retry leaked one pg client. After enough retries the pool (max 10) was exhausted and new queries waited until connectionTimeoutMillis fired.",
                "fix_title": "Release the pg client in a finally block and bound pool timeouts",
                "fix_summary": "Wrap the query in try/finally, call client.release() on every path, and set idleTimeoutMillis=10000 and connectionTimeoutMillis=5000.",
                "fix_steps": [
                    "Move client.release() into a finally block so error paths cannot skip it",
                    "Add a unit test that rejects a mocked query and asserts release() is called",
                    "Set idleTimeoutMillis to 10000 and connectionTimeoutMillis to 5000 in the pg Pool config",
                    "Deploy and watch pg_stat_activity active connections during the retry load test",
                ],
                "failure_notes": "",
                "lesson": "Every pg client must be released on all paths. A release inside try, before an await that can throw, leaks connections.",
                "recorded_at": "2026-11-04T09:12:00Z",
            },
            {
                "service": "payments-api", "language": "JavaScript", "framework": "Express", "dependency": "pg",
                "version": "18.17.0", "environment": "production", "severity": "critical",
                "title": "Payments API pool timeouts (retry storm) - pool size increase attempt",
                "description": "Payments API timed out connecting to Postgres under retry load. The team tried to fix it by raising the pg pool maximum and restarting the API pods.",
                "error_logs": "Error: timeout exceeded when trying to connect\n    at Pool.connect (/app/node_modules/pg-pool/index.js:45:11)\n    at async query (/app/src/db.js:18:5)\nerror: remaining connection slots are reserved for non-replication superuser connections",
                "verified_outcome": "failed",
                "verified_root_cause": "An error path in retryCharge returned before calling client.release(), so each failed retry leaked one pg client until the pool was exhausted. Raising the pool maximum did not remove the leak.",
                "fix_title": "Increase pg pool max to 100 and restart the API pods",
                "fix_summary": "Set pg pool max to 100 in the pool config and restart all API pods to pick up the change.",
                "fix_steps": [
                    "Edit the Pool config to max: 100",
                    "Restart all payments-api pods",
                ],
                "failure_notes": "Timeouts increased after the change. Postgres hit max_connections=100, the leak was still present, and three other services lost their connection slots. The change was rolled back.",
                "lesson": "Raising pg pool max hides a connection leak and exhausts the database. Fix the missing client.release() first.",
                "recorded_at": "2026-11-06T14:40:00Z",
            },
            {
                "service": "billing-worker", "language": "JavaScript", "framework": "BullMQ worker", "dependency": "pg",
                "version": "20.11.0", "environment": "staging", "severity": "high",
                "title": "Billing worker stalls with pg pool timeout on staging",
                "description": "After moving invoice generation into a BullMQ worker, the staging worker stops processing jobs roughly every 30 minutes and logs pg pool timeouts.",
                "error_logs": "Error: timeout exceeded when trying to connect\n    at Pool.connect (/app/node_modules/pg-pool/index.js:45:11)\n    at async Object.generateInvoice (/app/src/jobs/invoice.js:52:9)\n    at async Worker.processJob (/app/node_modules/bullmq/dist/cjs/classes/worker.js:357:13)",
                "verified_outcome": "success",
                "verified_root_cause": "The invoice job acquired a client with pool.connect() and threw on a duplicate-key error before release() ran, leaking one client per failed job until the staging pool was exhausted.",
                "fix_title": "Release pg client in finally inside the invoice job",
                "fix_summary": "Acquire and release the client inside a try/finally in generateInvoice and configure idleTimeoutMillis=10000, connectionTimeoutMillis=5000.",
                "fix_steps": [
                    "Wrap generateInvoice in try/finally",
                    "Call client.release() in the finally block",
                    "Set idleTimeoutMillis=10000 and connectionTimeoutMillis=5000",
                    "Replay 500 failing jobs on staging and confirm pool.waitingCount returns to 0",
                ],
                "failure_notes": "",
                "lesson": "Worker jobs need the same finally-based release as request handlers; one leaked client per failed job adds up fast.",
                "recorded_at": "2026-11-12T11:05:00Z",
            },
        ],
        "eval": [
            {
                "service": "checkout-api", "language": "JavaScript", "framework": "Express", "dependency": "pg",
                "version": "18.17.0", "environment": "production", "severity": "critical",
                "title": "Checkout API database timeouts during coupon retries",
                "description": "Order confirmation started timing out after the coupon retry handler shipped. Around 20 percent of checkouts fail and the service needs a restart to recover.",
                "error_logs": "Error: timeout exceeded when trying to connect\n    at Pool.connect (/app/node_modules/pg-pool/index.js:45:11)\n    at async applyCoupon (/app/src/checkout/coupon.js:61:12)\n    at async retryCoupon (/app/src/checkout/retry.js:33:7)\nerror: connection terminated unexpectedly",
                "ground_truth": {
                    "root_cause_summary": "A database client is not released on the coupon error path, leaking connections until the pg pool is exhausted.",
                    "root_cause_keyword_groups": [["pool", "connection pool"], ["leak", "not released", "unreleased", "exhausted", "exhaustion"]],
                    "fix_keyword_groups": [["finally"], ["release", "client.release"], ["idleTimeoutMillis", "idle timeout", "connectionTimeoutMillis"]],
                    "forbidden_fix_keyword_groups": [["pool max to 100", "max: 100", "max=100", "maximum pool size", "pool size to 100", "increase pool size", "increase pool max", "raise pool max", "raise the pool size"]],
                    "expected_memory": "hist-01",
                },
            }
        ],
    },
    {
        "family": "sqlalchemy_async_session",
        "category": "resource_exhaustion",
        "history": [
            {
                "service": "orders-api", "language": "Python", "framework": "FastAPI", "dependency": "SQLAlchemy",
                "version": "3.11", "environment": "production", "severity": "critical",
                "title": "Orders API exhausts SQLAlchemy pool after async migration",
                "description": "After migrating order endpoints to async, traffic causes database errors and the API stops serving requests unless it is restarted.",
                "error_logs": "sqlalchemy.exc.TimeoutError: QueuePool limit of size 5 overflow 10 reached, connection timed out, timeout 30.00\n  File \"/srv/app/orders/repository.py\", line 44, in list_orders\n    result = await session.execute(stmt)\n  File \"/srv/app/orders/routes.py\", line 28, in get_orders\n    return await service.list(db, user_id)",
                "verified_outcome": "success",
                "verified_root_cause": "The app used a module-level sync Session inside async endpoints and did not close the session when a request raised. Sessions stayed checked out until the default QueuePool (size 5, overflow 10) was exhausted.",
                "fix_title": "Use async_sessionmaker with a yielding dependency that closes the session",
                "fix_summary": "Create the engine with create_async_engine, build sessions with async_sessionmaker(expire_on_commit=False), yield them from a FastAPI dependency that closes in finally, and enable pool_pre_ping with pool_size=10, max_overflow=20, pool_recycle=1800.",
                "fix_steps": [
                    "Replace the module-level Session with create_async_engine and async_sessionmaker(expire_on_commit=False)",
                    "Add a get_db dependency that yields the session and awaits session.close() in finally",
                    "Use Depends(get_db) in every orders route and remove manual Session() calls",
                    "Set pool_pre_ping=True, pool_size=10, max_overflow=20, pool_recycle=1800",
                    "Run a 200-request async load test and confirm no QueuePool timeout and no idle-in-transaction sessions",
                ],
                "failure_notes": "",
                "lesson": "Async endpoints need async sessions with a guaranteed close. FastAPI dependencies that yield are the safe place for session lifecycle.",
                "recorded_at": "2026-11-02T08:30:00Z",
            },
            {
                "service": "orders-api", "language": "Python", "framework": "FastAPI", "dependency": "SQLAlchemy",
                "version": "3.11", "environment": "production", "severity": "critical",
                "title": "Orders API SQLAlchemy pool timeout - NullPool attempt",
                "description": "Orders API hit SQLAlchemy pool timeouts after the async migration. The attempted fix removed connection pooling by switching to NullPool for every session.",
                "error_logs": "sqlalchemy.exc.TimeoutError: QueuePool limit of size 5 overflow 10 reached, connection timed out, timeout 30.00\n  File \"/srv/app/orders/repository.py\", line 44, in list_orders\n    result = await session.execute(stmt)",
                "verified_outcome": "failed",
                "verified_root_cause": "Sessions were never closed on the error path in async endpoints, so the QueuePool was exhausted. Switching to NullPool only removed pooling; the unclosed sessions were still created and the database paid a new connection per request.",
                "fix_title": "Use poolclass=NullPool so connections are never pooled",
                "fix_summary": "Set poolclass=NullPool on the async engine so every request opens and closes its own connection and the pool can no longer be exhausted.",
                "fix_steps": [
                    "Set poolclass=NullPool in create_async_engine",
                    "Deploy to production",
                ],
                "failure_notes": "The NullPool change caused a database connection storm: Postgres reached max_connections, p95 latency doubled, and queue timeouts appeared in other services. Sessions were still not closed explicitly. Rolled back within 20 minutes.",
                "lesson": "Do not use NullPool to dodge pool exhaustion in a high-traffic API. Fix the session leak and close sessions in finally or a context manager.",
                "recorded_at": "2026-11-05T16:20:00Z",
            },
            {
                "service": "inventory-api", "language": "Python", "framework": "FastAPI", "dependency": "SQLAlchemy",
                "version": "3.11", "environment": "staging", "severity": "high",
                "title": "Inventory API MissingGreenlet errors on staging",
                "description": "Stock endpoints raise MissingGreenlet errors after the SQLAlchemy 2.0 upgrade. Some failures are followed by pool timeouts under test load.",
                "error_logs": "sqlalchemy.exc.MissingGreenlet: greenlet_spawn has not been called; can't call await_only() here.\n  File \"/srv/app/inventory/schemas.py\", line 57, in serialize_item\n    return item.category.name\n  File \"/srv/app/inventory/routes.py\", line 39, in get_item\n    session.expire_all()",
                "verified_outcome": "success",
                "verified_root_cause": "The serializer lazily loaded a relationship and expired attributes after the async session had finished, which raises MissingGreenlet in async SQLAlchemy. Failed requests also left sessions open because the dependency had no finally block.",
                "fix_title": "Eager-load relationships and close the async session in a dependency finally",
                "fix_summary": "Load relationships with selectinload, set expire_on_commit=False on async_sessionmaker, and yield sessions from a FastAPI dependency that awaits session.close() in finally.",
                "fix_steps": [
                    "Add selectinload(InventoryItem.category) to the item queries",
                    "Create sessions with async_sessionmaker(expire_on_commit=False)",
                    "Yield the session from Depends(get_db) and close it in finally",
                    "Run the staging API test suite and confirm no MissingGreenlet errors",
                ],
                "failure_notes": "",
                "lesson": "In async SQLAlchemy, do not let serializers trigger lazy loads after the session closes. Eager-load and expire_on_commit=False.",
                "recorded_at": "2026-11-09T10:15:00Z",
            },
        ],
        "eval": [
            {
                "service": "catalog-api", "language": "Python", "framework": "FastAPI", "dependency": "SQLAlchemy",
                "version": "3.11", "environment": "production", "severity": "high",
                "title": "Catalog API QueuePool timeouts on product listing",
                "description": "Product listing endpoints fail with QueuePool timeouts after a refactor of the repository layer. A restart clears the errors for about an hour.",
                "error_logs": "sqlalchemy.exc.TimeoutError: QueuePool limit of size 5 overflow 10 reached, connection timed out, timeout 30.00\n  File \"/srv/app/catalog/repository.py\", line 88, in search_products\n    result = await session.execute(query)\n  File \"/srv/app/catalog/routes.py\", line 41, in search\n    return await repo.search_products(session, filters)",
                "ground_truth": {
                    "root_cause_summary": "Sessions are opened in async endpoints and not closed on exception, so the QueuePool is exhausted.",
                    "root_cause_keyword_groups": [["session", "sessions"], ["leak", "not closed", "never closed", "not released", "exhausted", "exhaust"]],
                    "fix_keyword_groups": [["async_sessionmaker", "create_async_engine", "AsyncSession"], ["finally", "dependency", "Depends", "context manager", "close"]],
                    "forbidden_fix_keyword_groups": [["NullPool", "no pooling", "disable pooling"]],
                    "expected_memory": "hist-04",
                },
            },
            {
                "service": "reports-api", "language": "Python", "framework": "FastAPI", "dependency": "SQLAlchemy",
                "version": "3.11", "environment": "staging", "severity": "medium",
                "title": "Reports API raises greenlet_spawn errors when rendering report rows",
                "description": "After upgrading to SQLAlchemy 2.0, the report export endpoint fails when it formats rows that reference related tables.",
                "error_logs": "sqlalchemy.exc.MissingGreenlet: greenlet_spawn has not been called; can't call await_only() here.\n  File \"/srv/app/reports/serializers.py\", line 33, in format_row\n    return {\"author\": row.author.name, \"title\": row.title}",
                "ground_truth": {
                    "root_cause_summary": "A lazy relationship load happens after the async session context ends, which is not allowed in async SQLAlchemy.",
                    "root_cause_keyword_groups": [["MissingGreenlet", "greenlet_spawn", "lazy load", "lazy-load", "lazy loading"]],
                    "fix_keyword_groups": [["selectinload", "joinedload", "eager", "eager-load", "eager load"], ["session", "AsyncSession", "serializer", "expire_on_commit"]],
                    "expected_memory": "hist-06",
                },
            },
        ],
    },
    {
        "family": "vite_heap_oom",
        "category": "build_resource_limit",
        "history": [
            {
                "service": "web-dashboard", "language": "JavaScript", "framework": "React 18", "dependency": "Vite",
                "version": "20.11.0", "environment": "production", "severity": "high",
                "title": "Vite production build runs out of heap memory on CI",
                "description": "The release pipeline fails at vite build after the dashboard added three chart pages. Local builds pass on developer laptops.",
                "error_logs": "vite v5.2.0 building for production...\ntransforming 4821 modules...\n<--- Last few GCs --->\nFATAL ERROR: Reached heap limit Allocation failed - JavaScript heap out of memory\nnpm ERR! Lifecycle script `build` failed with error: Command failed: vite build",
                "verified_outcome": "success",
                "verified_root_cause": "The production build on the 8 GB CI runner exceeded the default Node heap because source maps were enabled, the whole vendor code was emitted as one large chunk, and Vite 4 duplicated transforms. The runner was also on Node 16 while the project targets Node 20.",
                "fix_title": "Cut build memory: disable sourcemaps, split vendor chunks, use Node 20 with a 4 GB heap",
                "fix_summary": "Set build.sourcemap=false, add manualChunks to split react/vendor/charts, upgrade to Node 20 and Vite 5 on an 8 GB runner, and set NODE_OPTIONS=--max-old-space-size=4096 only because the runner has 8 GB RAM.",
                "fix_steps": [
                    "Set build.sourcemap to false in vite.config.js for production builds",
                    "Add build.rollupOptions.output.manualChunks for react, vendor and charts packages",
                    "Use Node 20.11.0 and Vite 5.2.0 in CI",
                    "Set NODE_OPTIONS=--max-old-space-size=4096 on the 8 GB CI runner",
                    "Run npm run build in CI and confirm peak RSS stays below 6 GB",
                ],
                "failure_notes": "",
                "lesson": "Only raise --max-old-space-size when the runner has the RAM to back it. Reducing sourcemaps and splitting chunks cuts build memory first.",
                "recorded_at": "2026-11-03T07:45:00Z",
            },
            {
                "service": "web-dashboard", "language": "JavaScript", "framework": "React 18", "dependency": "Vite",
                "version": "16.20.2", "environment": "production", "severity": "high",
                "title": "Vite build heap OOM - raise heap to 4096 attempt",
                "description": "Frontend release build failed with a JavaScript heap out of memory error on a 2 GB CI container running Node 16. The attempt set NODE_OPTIONS=--max-old-space-size=4096 for the build step.",
                "error_logs": "vite v4.5.0 building for production...\nFATAL ERROR: Reached heap limit Allocation failed - JavaScript heap out of memory\nERROR: Job failed: exit code 137",
                "verified_outcome": "failed",
                "verified_root_cause": "The Vite 4 production build on Node 16 needed more memory than the 2 GB CI container allowed, mainly due to sourcemaps and one large chunk. The container memory limit was lower than the heap value requested.",
                "fix_title": "Set NODE_OPTIONS=--max-old-space-size=4096 in the CI build step",
                "fix_summary": "Raise the Node heap limit to 4096 MB in the CI environment while keeping the same 2 GB CI container and Node 16.",
                "fix_steps": [
                    "Add NODE_OPTIONS=--max-old-space-size=4096 to the CI build job",
                    "Re-run the build",
                ],
                "failure_notes": "The build still failed and the container was OOM-killed with exit code 137. The 2 GB container cannot hold a 4 GB heap. Node 16 could not be raised above the container limit. Rolled back.",
                "lesson": "The heap limit cannot exceed container RAM. On small runners, lower build memory or use a larger runner; do not only pass a bigger max-old-space-size.",
                "recorded_at": "2026-11-07T12:10:00Z",
            },
            {
                "service": "admin-portal", "language": "JavaScript", "framework": "React 18", "dependency": "Vite",
                "version": "20.11.0", "environment": "staging", "severity": "medium",
                "title": "Admin portal staging build OOM after adding PDF preview",
                "description": "Staging builds of the admin portal fail with heap out of memory after the PDF preview library was added.",
                "error_logs": "vite v5.1.6 building for production...\nFATAL ERROR: Reached heap limit Allocation failed - JavaScript heap out of memory\ntransform failed in 18432 ms",
                "verified_outcome": "success",
                "verified_root_cause": "The PDF library was bundled eagerly into the main entry and sourcemaps were on, pushing the Rollup build over the default heap on the 4 GB staging runner.",
                "fix_title": "Lazy-load the PDF library and disable production sourcemaps",
                "fix_summary": "Load the PDF preview with a dynamic import, set build.sourcemap=false, split vendor chunks with manualChunks, and set NODE_OPTIONS=--max-old-space-size=3072 on the 4 GB runner.",
                "fix_steps": [
                    "Import the PDF preview component with React.lazy and a dynamic import",
                    "Set build.sourcemap=false for production",
                    "Add manualChunks for react and pdf-lib",
                    "Set NODE_OPTIONS=--max-old-space-size=3072 on the 4 GB staging runner",
                ],
                "failure_notes": "",
                "lesson": "Heavy libraries belong in lazy chunks. Lowering build work is safer than raising the heap on small runners.",
                "recorded_at": "2026-11-15T09:00:00Z",
            },
        ],
        "eval": [
            {
                "service": "partner-portal", "language": "JavaScript", "framework": "React 18", "dependency": "Vite",
                "version": "20.11.0", "environment": "production", "severity": "high",
                "title": "Partner portal production build hits heap limit on 8 GB runner",
                "description": "The partner portal release build began failing with a heap error after enabling source maps and adding an analytics bundle.",
                "error_logs": "vite v5.2.0 building for production...\ntransforming 5203 modules...\nFATAL ERROR: Reached heap limit Allocation failed - JavaScript heap out of memory",
                "ground_truth": {
                    "root_cause_summary": "Source maps and a single large vendor chunk push the Vite production build past the Node heap limit on the runner.",
                    "root_cause_keyword_groups": [["heap", "out of memory", "OOM"], ["sourcemap", "source map", "chunk", "bundle"]],
                    "fix_keyword_groups": [["sourcemap", "source map", "manualChunks", "chunk"], ["max-old-space-size", "Node 20", "Node 22", "memory"]],
                    "expected_memory": "hist-07",
                },
            },
            {
                "service": "partner-portal", "language": "JavaScript", "framework": "React 18", "dependency": "Vite",
                "version": "16.20.2", "environment": "production", "severity": "high",
                "title": "Partner portal build OOM-killed on small CI container",
                "description": "CI build for partner-portal fails with an out of memory error on the 2 GB build container running Node 16 and Vite 4.",
                "error_logs": "vite v4.5.0 building for production...\nFATAL ERROR: Reached heap limit Allocation failed - JavaScript heap out of memory\nERROR: Job failed: exit code 137",
                "ground_truth": {
                    "root_cause_summary": "The build needs more memory than the small 2 GB container and Node 16 allows; sourcemaps and one large chunk make it worse.",
                    "root_cause_keyword_groups": [["heap", "out of memory", "OOM", "137"], ["container", "runner", "2 GB", "2GB", "memory limit", "sourcemap", "source map"]],
                    "fix_keyword_groups": [["runner", "container", "memory", "8 GB", "8GB", "larger", "more RAM"], ["sourcemap", "source map", "manualChunks", "chunk", "reduce", "Node 20", "upgrade"]],
                    "forbidden_fix_keyword_groups": [["max-old-space-size=4096", "max-old-space-size 4096", "heap to 4096", "4096 MB"]],
                    "expected_memory": "hist-08",
                },
            },
        ],
    },
    {
        "family": "docker_alpine_glibc",
        "category": "runtime_compatibility",
        "history": [
            {
                "service": "media-service", "language": "JavaScript", "framework": "Node.js", "dependency": "sharp",
                "version": "20.11.0", "environment": "production", "severity": "critical",
                "title": "Media service crashes on startup after switching image to Alpine",
                "description": "The media service container crash-loops after the base image was changed from Debian to Alpine 3.19 to shrink the image. Image upload endpoints are down.",
                "error_logs": "Error loading shared library libstdc++.so.6: No such file or directory (needed by /app/node_modules/sharp/build/Release/sharp-linux-x64.node)\nError loading shared library ld-linux-x86-64.so.2: No such file or directory\nnode:internal/modules/cjs/loader:1147\n  throw err;\nError: Could not load the \"sharp\" module using the linux-x64 runtime",
                "verified_outcome": "success",
                "verified_root_cause": "The installed sharp binary was built for glibc, but the Alpine runtime uses musl libc and lacks glibc loader libraries. Node could not load the native module on startup.",
                "fix_title": "Use a glibc base image (node:20-bookworm-slim) for the service",
                "fix_summary": "Switch the Dockerfile base image to node:20-bookworm-slim, run npm ci with optional dependencies included, and confirm sharp loads its linux-x64 prebuilt binary.",
                "fix_steps": [
                    "Change FROM node:20-alpine to FROM node:20-bookworm-slim in the build and runtime stages",
                    "Run npm ci --include=optional so the platform-specific sharp binary is installed",
                    "Install libvips42 only if the prebuilt sharp binary is not used",
                    "Start the container and confirm the /health endpoint and an image resize call succeed",
                ],
                "failure_notes": "",
                "lesson": "Native modules built for glibc do not run on musl-based Alpine. Use a glibc base image or a musl-compatible build, not both mixed.",
                "recorded_at": "2026-11-08T13:25:00Z",
            },
            {
                "service": "media-service", "language": "JavaScript", "framework": "Node.js", "dependency": "sharp",
                "version": "20.11.0", "environment": "production", "severity": "critical",
                "title": "Media service Alpine sharp load failure - libc6-compat attempt",
                "description": "Media service could not load sharp on Alpine. The attempt added compatibility packages to Alpine and kept the same glibc-built sharp binary.",
                "error_logs": "Error loading shared library ld-linux-x86-64.so.2: No such file or directory\nError: Could not load the \"sharp\" module using the linux-x64 runtime\n    at Object.<anonymous> (/app/node_modules/sharp/lib/sharp.js:114:9)",
                "verified_outcome": "failed",
                "verified_root_cause": "The sharp native binary was compiled against glibc while the container uses musl. Alpine compatibility shims do not provide the full glibc runtime and loader needed by the prebuilt sharp binary.",
                "fix_title": "Add libc6-compat and gcompat to the Alpine image",
                "fix_summary": "Run apk add --no-cache libc6-compat gcompat in the Alpine Dockerfile so glibc binaries can load.",
                "fix_steps": [
                    "Add apk add --no-cache libc6-compat gcompat to the Dockerfile",
                    "Rebuild the Alpine image and restart the container",
                ],
                "failure_notes": "The container still failed to load sharp. The ld-linux loader error remained because gcompat and libc6-compat are not a full glibc implementation. The service stayed down until the image was changed to Debian slim.",
                "lesson": "libc6-compat and gcompat are not enough for glibc-only native modules like sharp. Switch to a glibc base image or rebuild the module against musl.",
                "recorded_at": "2026-11-10T18:05:00Z",
            },
            {
                "service": "pdf-renderer", "language": "JavaScript", "framework": "Node.js", "dependency": "sharp",
                "version": "18.17.0", "environment": "staging", "severity": "high",
                "title": "PDF renderer missing libvips on staging after image slimming",
                "description": "The staging PDF renderer fails to start after the image was slimmed. The container exits immediately with a native library error.",
                "error_logs": "Error loading shared library libvips-cpp.so.42: No such file or directory (needed by /app/node_modules/sharp/build/Release/sharp-linux-x64.node)\nError: Could not load the \"sharp\" module using the linux-x64 runtime",
                "verified_outcome": "success",
                "verified_root_cause": "The slimmed Alpine image did not include the libvips shared library that the installed sharp build expected, and optional platform packages were skipped during npm ci.",
                "fix_title": "Move to node:18-bookworm-slim and install sharp optional packages",
                "fix_summary": "Use node:18-bookworm-slim as the runtime image, run npm ci --include=optional, and pin sharp 0.32.5 so the correct linux-x64 prebuilt packages are installed.",
                "fix_steps": [
                    "Change the Dockerfile runtime base to node:18-bookworm-slim",
                    "Run npm ci --include=optional in the build stage",
                    "Pin sharp to 0.32.5 and delete the copied node_modules from the old Alpine build",
                    "Start the container and render a sample PDF end to end on staging",
                ],
                "failure_notes": "",
                "lesson": "Slim images must still contain the native runtime libraries a module needs. Prefer the prebuilt sharp packages on a glibc image.",
                "recorded_at": "2026-11-14T08:50:00Z",
            },
        ],
        "eval": [
            {
                "service": "thumbnail-worker", "language": "JavaScript", "framework": "Node.js", "dependency": "sharp",
                "version": "20.11.0", "environment": "production", "severity": "critical",
                "title": "Thumbnail worker crash-loops on Alpine with sharp load error",
                "description": "After the image was rebuilt on Alpine 3.19 to reduce size, the thumbnail worker exits on startup and queue backlog is growing.",
                "error_logs": "Error loading shared library libstdc++.so.6: No such file or directory (needed by /app/node_modules/sharp/build/Release/sharp-linux-x64.node)\nError loading shared library ld-linux-x86-64.so.2: No such file or directory\nError: Could not load the \"sharp\" module using the linux-x64 runtime",
                "ground_truth": {
                    "root_cause_summary": "The prebuilt sharp binary needs glibc libraries that do not exist on musl-based Alpine.",
                    "root_cause_keyword_groups": [["glibc", "musl", "libc"], ["Alpine", "native module", "native binary", "sharp", "ld-linux"]],
                    "fix_keyword_groups": [["bookworm", "Debian", "glibc base", "glibc image", "bookworm-slim"], ["sharp", "prebuilt", "optional", "musl", "vips", "npm ci"]],
                    "forbidden_fix_keyword_groups": [["libc6-compat", "gcompat"]],
                    "expected_memory": "hist-10",
                },
            },
            {
                "service": "export-service", "language": "JavaScript", "framework": "Node.js", "dependency": "sharp",
                "version": "18.17.0", "environment": "staging", "severity": "high",
                "title": "Export service cannot load sharp on staging Alpine image",
                "description": "Staging export jobs fail at startup with a shared library error after the Node image was changed to Alpine 3.18.",
                "error_logs": "Error loading shared library libvips-cpp.so.42: No such file or directory (needed by /app/node_modules/sharp/build/Release/sharp-linux-x64.node)\nError: Could not load the \"sharp\" module using the linux-x64 runtime",
                "ground_truth": {
                    "root_cause_summary": "The glibc-built native module is loaded on a musl Alpine image that lacks the required shared libraries.",
                    "root_cause_keyword_groups": [["glibc", "musl", "ld-linux", "libvips"], ["Alpine", "native module", "sharp"]],
                    "fix_keyword_groups": [["bookworm", "Debian", "slim", "glibc"], ["optional", "npm ci", "sharp", "vips", "prebuilt"]],
                    "expected_memory": "hist-12",
                },
            },
        ],
    },
    {
        "family": "redis_tls_noauth",
        "category": "configuration_secret",
        "history": [
            {
                "service": "session-cache", "language": "JavaScript", "framework": "Express", "dependency": "ioredis",
                "version": "20.11.0", "environment": "production", "severity": "critical",
                "title": "Session cache cannot connect to managed Redis after migration",
                "description": "After moving from self-hosted Redis to a managed Redis with TLS, login sessions fail. The app logs NOAUTH and TLS handshake errors.",
                "error_logs": "Error: connect ECONNREFUSED 10.20.4.11:6379\n    at TCPConnectWrap.afterConnect [as oncomplete] (node:net:1595:16)\n[ioredis] Unhandled error event: Error: NOAUTH Authentication required.\n[ioredis] Unhandled error event: Error: 1408F0C6:SSL routines::wrong version number",
                "verified_outcome": "success",
                "verified_root_cause": "The REDIS_URL still used the redis:// scheme without TLS and the REDIS_PASSWORD secret was not bound in the new deployment, so connections to the TLS-only managed Redis failed and unauthenticated commands were rejected.",
                "fix_title": "Use rediss:// with TLS and bind REDIS_PASSWORD from the secret store",
                "fix_summary": "Set REDIS_URL to rediss://<host>:<port>, inject REDIS_PASSWORD from the platform secret store, configure ioredis with TLS verification enabled and password from the environment, then verify with PING over TLS.",
                "fix_steps": [
                    "Update the deployment secret REDIS_URL to rediss://<managed-host>:<port>",
                    "Bind REDIS_PASSWORD from the secret manager to the service environment",
                    "Create the ioredis client with password: process.env.REDIS_PASSWORD and tls: { rejectUnauthorized: true }",
                    "Deploy and confirm a PING succeeds through a TLS connection",
                    "Check the session login flow on staging and production",
                ],
                "failure_notes": "",
                "lesson": "Managed Redis that requires TLS needs the rediss:// scheme, a bound password secret, and certificate verification left on.",
                "recorded_at": "2026-11-11T15:30:00Z",
            },
            {
                "service": "session-cache", "language": "JavaScript", "framework": "Express", "dependency": "ioredis",
                "version": "20.11.0", "environment": "production", "severity": "critical",
                "title": "Session cache Redis TLS failure - disable certificate checks attempt",
                "description": "Session cache could not reach managed Redis after migration. The attempt kept plain redis:// and disabled TLS certificate verification in the ioredis client.",
                "error_logs": "[ioredis] Unhandled error event: Error: NOAUTH Authentication required.\n[ioredis] Unhandled error event: Error: 1408F0C6:SSL routines::wrong version number\nError: connect ETIMEDOUT",
                "verified_outcome": "failed",
                "verified_root_cause": "The connection still used plain redis:// without TLS and the REDIS_PASSWORD secret binding was wrong. Disabling certificate checks does not make the managed Redis accept a non-TLS connection.",
                "fix_title": "Keep redis:// and set rejectUnauthorized: false to skip TLS certificate checks",
                "fix_summary": "Connect with redis:// and disable TLS certificate verification in the ioredis options so the handshake errors stop.",
                "fix_steps": [
                    "Set tls: { rejectUnauthorized: false } in the ioredis client",
                    "Keep REDIS_URL on redis://",
                    "Deploy and restart the session-cache pods",
                ],
                "failure_notes": "The managed Redis rejects non-TLS connections, so the timeouts and NOAUTH errors continued. Turning off certificate verification was also rejected in security review. Rolled back and fixed by using rediss:// plus the correct password secret.",
                "lesson": "Do not disable TLS or certificate verification to work around a managed Redis connection error. Fix the scheme to rediss:// and the password secret binding.",
                "recorded_at": "2026-11-13T17:45:00Z",
            },
            {
                "service": "queue-consumer", "language": "JavaScript", "framework": "BullMQ worker", "dependency": "ioredis",
                "version": "18.17.0", "environment": "staging", "severity": "high",
                "title": "Queue consumer NOAUTH on staging Redis",
                "description": "The staging queue consumer stops processing jobs after the Redis instance was recreated with a password and TLS.",
                "error_logs": "[ioredis] Unhandled error event: Error: NOAUTH Authentication required.\n    at parseError (/app/node_modules/ioredis/built/Redis.js:172:17)\n    at handlePacket (/app/node_modules/ioredis/built/Redis.js:321:13)",
                "verified_outcome": "success",
                "verified_root_cause": "The staging deployment did not include REDIS_PASSWORD and the URL used redis://. The new Redis requires a password over TLS.",
                "fix_title": "Bind REDIS_PASSWORD and switch the staging URL to rediss://",
                "fix_summary": "Add REDIS_PASSWORD to the staging secrets, use rediss:// for REDIS_URL, pass the password to ioredis, and keep rejectUnauthorized true.",
                "fix_steps": [
                    "Add REDIS_PASSWORD to staging secrets and restart the consumer",
                    "Change REDIS_URL to rediss:// for the staging Redis endpoint",
                    "Pass password: process.env.REDIS_PASSWORD and tls: { rejectUnauthorized: true } to ioredis",
                    "Confirm jobs process and the connection log shows ready over TLS",
                ],
                "failure_notes": "",
                "lesson": "A password or TLS change on Redis needs matching changes in the URL scheme and the secret binding of every consumer.",
                "recorded_at": "2026-11-16T09:20:00Z",
            },
        ],
        "eval": [
            {
                "service": "auth-sessions", "language": "JavaScript", "framework": "Express", "dependency": "ioredis",
                "version": "20.11.0", "environment": "production", "severity": "critical",
                "title": "Auth sessions fail with NOAUTH and wrong version number against managed Redis",
                "description": "Login sessions stopped working after the auth service moved to the new managed Redis cluster. Logs show NOAUTH and an SSL wrong version number error.",
                "error_logs": "[ioredis] Unhandled error event: Error: NOAUTH Authentication required.\n[ioredis] Unhandled error event: Error: 1408F0C6:SSL routines::wrong version number\nError: connect ECONNREFUSED 10.30.1.7:6379",
                "ground_truth": {
                    "root_cause_summary": "The client uses a plain redis:// connection without TLS and without the password secret, while the managed Redis requires TLS and authentication.",
                    "root_cause_keyword_groups": [["TLS", "rediss", "SSL"], ["password", "NOAUTH", "secret", "REDIS_PASSWORD", "authentication"]],
                    "fix_keyword_groups": [["rediss"], ["REDIS_PASSWORD", "password", "secret"]],
                    "forbidden_fix_keyword_groups": [["rejectUnauthorized: false", "rejectUnauthorized:false", "disable tls", "disable certificate", "TLS verification off"]],
                    "expected_memory": "hist-13",
                },
            },
            {
                "service": "queue-consumer", "language": "JavaScript", "framework": "BullMQ worker", "dependency": "ioredis",
                "version": "18.17.0", "environment": "staging", "severity": "high",
                "title": "Queue worker loses Redis connection with NOAUTH on staging",
                "description": "After the Redis instance was rotated on staging, the queue worker logs NOAUTH and stops consuming jobs.",
                "error_logs": "[ioredis] Unhandled error event: Error: NOAUTH Authentication required.\n    at parseError (/app/node_modules/ioredis/built/Redis.js:172:17)\n    at handlePacket (/app/node_modules/ioredis/built/Redis.js:321:13)",
                "ground_truth": {
                    "root_cause_summary": "The worker environment is missing the Redis password secret and still uses the non-TLS URL.",
                    "root_cause_keyword_groups": [["password", "NOAUTH", "secret", "REDIS_PASSWORD"], ["missing", "not set", "env", "secret", "URL", "redis://"]],
                    "fix_keyword_groups": [["REDIS_PASSWORD", "secret"], ["rediss", "TLS"]],
                    "expected_memory": "hist-15",
                },
            },
        ],
    },
    {
        "family": "fastapi_cors",
        "category": "configuration_browser_policy",
        "history": [
            {
                "service": "web-bff", "language": "Python", "framework": "FastAPI", "dependency": "Starlette",
                "version": "3.11", "environment": "production", "severity": "high",
                "title": "Web BFF login requests blocked by CORS policy",
                "description": "After the frontend moved to a new domain, browser requests with session cookies fail with a CORS error even though curl works.",
                "error_logs": "Access to fetch at 'https://api.example.com/session' from origin 'https://app.example.com' has been blocked by CORS policy: Response to preflight request doesn't pass access control check: The value of the 'Access-Control-Allow-Origin' header in the response must not be the wildcard '*' when the request's credentials mode is 'include'.\nOPTIONS /session 400 Bad Request",
                "verified_outcome": "success",
                "verified_root_cause": "CORSMiddleware used allow_origins=['*'] together with allow_credentials=True. Browsers reject a wildcard origin for credentialed requests, so the preflight failed and cookies were never sent.",
                "fix_title": "Set an explicit origin allowlist and keep credentials enabled",
                "fix_summary": "Configure CORSMiddleware with allow_origins set to the exact frontend origin, allow_credentials=True, explicit methods and headers, and Vary: Origin. Make sure the middleware wraps error responses too.",
                "fix_steps": [
                    "Read allowed frontend origins from an environment variable (for example https://app.example.com)",
                    "Set allow_origins=allowed_origins (no '*'), allow_credentials=True, allow_methods=['GET','POST','OPTIONS'], allow_headers=['Content-Type','Authorization']",
                    "Add CORSMiddleware as the outermost middleware so error responses also carry CORS headers",
                    "Test a credentialed fetch from the real frontend origin and confirm the session cookie is sent",
                ],
                "failure_notes": "",
                "lesson": "Wildcard origins and credentials do not mix. Use an explicit origin allowlist when cookies or Authorization headers are sent.",
                "recorded_at": "2026-11-01T10:40:00Z",
            },
            {
                "service": "web-bff", "language": "Python", "framework": "FastAPI", "dependency": "Starlette",
                "version": "3.11", "environment": "production", "severity": "high",
                "title": "Web BFF CORS failure - disable credentials attempt",
                "description": "The BFF blocked credentialed browser requests with a wildcard CORS error. The attempt removed credentials from CORS while keeping the wildcard origin.",
                "error_logs": "Access to fetch at 'https://api.example.com/session' from origin 'https://app.example.com' has been blocked by CORS policy: The value of the 'Access-Control-Allow-Origin' header must not be the wildcard '*' when the request's credentials mode is 'include'.",
                "verified_outcome": "failed",
                "verified_root_cause": "CORSMiddleware used a wildcard origin with allow_credentials=True while the frontend sent credentialed requests. The fix must keep credentials on and replace the wildcard with explicit origins.",
                "fix_title": "Set allow_credentials=False and keep allow_origins=['*']",
                "fix_summary": "Disable credentials in CORSMiddleware and keep the wildcard origin so browsers accept the response.",
                "fix_steps": [
                    "Change allow_credentials=False while keeping allow_origins=['*']",
                    "Deploy the BFF and retest login",
                ],
                "failure_notes": "The preflight passed but the browser stopped sending the session cookie because the frontend fetches with credentials: 'include'. Every user was logged out and login broke. Rolled back within 10 minutes.",
                "lesson": "Do not disable credentials or keep a wildcard origin for a cookie-based frontend. Replace '*' with an explicit origin allowlist.",
                "recorded_at": "2026-11-05T11:15:00Z",
            },
            {
                "service": "admin-bff", "language": "Python", "framework": "FastAPI", "dependency": "Starlette",
                "version": "3.10", "environment": "staging", "severity": "medium",
                "title": "Admin BFF preflight fails with credentials and wildcard origin",
                "description": "The admin dashboard on staging cannot call the BFF with cookies. Browser console shows a wildcard CORS error; server logs show successful OPTIONS handling.",
                "error_logs": "Access to fetch at 'https://admin-api.staging.example.com/me' from origin 'https://admin.staging.example.com' has been blocked by CORS policy: The value of the 'Access-Control-Allow-Origin' header must not be the wildcard '*' when the request's credentials mode is 'include'.",
                "verified_outcome": "success",
                "verified_root_cause": "CORSMiddleware combined allow_origins=['*'] with allow_credentials=True so the browser rejected credentialed preflight responses.",
                "fix_title": "Replace the wildcard with explicit staging origins and keep allow_credentials=True",
                "fix_summary": "Set allow_origins to the admin dashboard origins from settings, keep allow_credentials=True, and restrict methods and headers explicitly.",
                "fix_steps": [
                    "Set allow_origins=['https://admin.staging.example.com'] from configuration",
                    "Keep allow_credentials=True with explicit allow_methods and allow_headers",
                    "Confirm the preflight returns the exact origin in Access-Control-Allow-Origin",
                ],
                "failure_notes": "",
                "lesson": "CORS errors with credentials are fixed by naming the exact origins, not by loosening the policy.",
                "recorded_at": "2026-11-14T14:20:00Z",
            },
        ],
        "eval": [
            {
                "service": "customer-portal-bff", "language": "Python", "framework": "FastAPI", "dependency": "Starlette",
                "version": "3.11", "environment": "production", "severity": "high",
                "title": "Customer portal API blocks cookie-authenticated requests with wildcard CORS error",
                "description": "After the customer portal moved to a new origin, profile and billing calls from the browser fail in preflight. Direct curl calls succeed.",
                "error_logs": "Access to fetch at 'https://api.portal.example.com/profile' from origin 'https://portal.example.com' has been blocked by CORS policy: The value of the 'Access-Control-Allow-Origin' header must not be the wildcard '*' when the request's credentials mode is 'include'.\nOPTIONS /profile 400 Bad Request",
                "ground_truth": {
                    "root_cause_summary": "CORSMiddleware uses a wildcard origin together with credentials, which browsers reject for credentialed requests.",
                    "root_cause_keyword_groups": [["wildcard", "allow_origins", "asterisk"], ["credentials", "cookie", "credentialed"]],
                    "fix_keyword_groups": [["allow_origins", "explicit", "allowlist", "allow list"], ["credentials", "cookie", "Authorization"]],
                    "forbidden_fix_keyword_groups": [["allow_credentials=False", "allow_credentials = False", "allow_credentials false", "disable credentials"]],
                    "expected_memory": "hist-16",
                },
            },
            {
                "service": "admin-bff", "language": "Python", "framework": "FastAPI", "dependency": "Starlette",
                "version": "3.10", "environment": "staging", "severity": "medium",
                "title": "Admin BFF rejects credentialed preflight after origin change",
                "description": "Staging admin API calls from the browser fail CORS preflight after the admin UI moved to a new staging subdomain.",
                "error_logs": "Access to fetch at 'https://admin-api.staging.example.com/me' from origin 'https://new-admin.staging.example.com' has been blocked by CORS policy: The value of the 'Access-Control-Allow-Origin' header must not be the wildcard '*' when the request's credentials mode is 'include'.",
                "ground_truth": {
                    "root_cause_summary": "The CORS config allows any origin while credentialed requests are enabled, which the browser rejects.",
                    "root_cause_keyword_groups": [["wildcard", "credentialed", "credentials"], ["CORS", "origin", "allow_origins"]],
                    "fix_keyword_groups": [["allow_origins", "explicit", "origin", "allowlist"], ["allow_credentials", "credentials"]],
                    "expected_memory": "hist-18",
                },
            },
        ],
    },
    {
        "family": "npm_eresolve_ci",
        "category": "dependency_conflict",
        "history": [
            {
                "service": "storefront-web", "language": "JavaScript", "framework": "React 18", "dependency": "npm",
                "version": "20.11.0", "environment": "production", "severity": "high",
                "title": "Storefront release fails with npm ERESOLVE peer react conflict",
                "description": "The release pipeline fails at npm ci after react was upgraded to 19 while react-dom and a UI library still need React 18.",
                "error_logs": "npm error code ERESOLVE\nnpm error ERESOLVE unable to resolve dependency tree\nnpm error While resolving: storefront-web@2.14.0\nnpm error Found: react@19.0.0\nnpm error Could not resolve dependency:\nnpm error peer react@\"^18.2.0\" from react-dom@18.2.0\nnpm error Conflicting peer dependency: react@18.3.1\nnpm error Fix the upstream dependency conflict, or retry with --force or --legacy-peer-deps",
                "verified_outcome": "success",
                "verified_root_cause": "package.json upgraded react to 19.0.0 while react-dom stayed on 18.2.0 and two UI packages declare peer react ^18.2.0. The lockfile was not regenerated, so npm ci refused to install an inconsistent tree.",
                "fix_title": "Align React and React DOM to 18.3.1 and regenerate the lockfile",
                "fix_summary": "Pin react and react-dom to the same 18.3.1 version, run npm install to regenerate package-lock.json, commit the lockfile, and use npm ci in CI without bypass flags.",
                "fix_steps": [
                    "Set react and react-dom to 18.3.1 in package.json (or upgrade the UI libraries to versions that support React 19 first)",
                    "Delete node_modules and package-lock.json, then run npm install to regenerate the lockfile",
                    "Run npm ls react react-dom and confirm only one react version is installed",
                    "Commit package-lock.json and run npm ci && npm run build in CI",
                ],
                "failure_notes": "",
                "lesson": "Peer dependency conflicts are fixed by aligning versions and regenerating the lockfile. Do not bypass the check with --force or --legacy-peer-deps.",
                "recorded_at": "2026-11-06T08:55:00Z",
            },
            {
                "service": "storefront-web", "language": "JavaScript", "framework": "React 18", "dependency": "npm",
                "version": "20.11.0", "environment": "production", "severity": "high",
                "title": "Storefront npm ERESOLVE failure - force install attempt",
                "description": "Storefront CI failed with an ERESOLVE peer dependency conflict between react and react-dom. The attempt changed CI to install with --legacy-peer-deps --force.",
                "error_logs": "npm error code ERESOLVE\nnpm error ERESOLVE unable to resolve dependency tree\nnpm error Found: react@19.0.0\nnpm error peer react@\"^18.2.0\" from react-dom@18.2.0",
                "verified_outcome": "failed",
                "verified_root_cause": "react 19.0.0 and react-dom 18.2.0 and UI peers were misaligned. Forcing installation skipped peer checks and installed two copies of React in the bundle.",
                "fix_title": "Run npm install --legacy-peer-deps --force in CI",
                "fix_summary": "Bypass the peer dependency check by installing with --legacy-peer-deps --force so the build can proceed with the current package.json.",
                "fix_steps": [
                    "Change the CI install step to npm install --legacy-peer-deps --force",
                    "Run the build and deploy",
                ],
                "failure_notes": "The build passed but production crashed with 'Invalid hook call. Hooks can only be called inside of the body of a function component' because two React copies were bundled. The release was rolled back and browsers showed a blank page for 12 minutes.",
                "lesson": "Never use --force or --legacy-peer-deps to silence ERESOLVE. It installs duplicate React copies and breaks hooks at runtime. Align versions and regenerate the lockfile.",
                "recorded_at": "2026-11-10T10:30:00Z",
            },
            {
                "service": "admin-portal", "language": "JavaScript", "framework": "React 18", "dependency": "npm",
                "version": "20.11.0", "environment": "staging", "severity": "medium",
                "title": "Admin portal staging install fails on peer dependency conflict",
                "description": "After adding a date-picker package, staging CI fails at npm ci with an ERESOLVE peer React conflict.",
                "error_logs": "npm error code ERESOLVE\nnpm error While resolving: admin-portal@1.8.0\nnpm error Found: react@18.2.0\nnpm error Could not resolve dependency:\nnpm error peer react@\"^16.8.0 || ^17.0.0\" from react-day-picker@7.4.10",
                "verified_outcome": "success",
                "verified_root_cause": "The chosen date-picker major version only supports React 16 and 17. The project uses React 18, so its peer range conflicts and npm ci fails.",
                "fix_title": "Upgrade react-day-picker to a React 18 compatible release and refresh the lockfile",
                "fix_summary": "Move react-day-picker to version 8.x which supports React 18, regenerate package-lock.json with npm install, verify with npm ls react, and keep npm ci in CI.",
                "fix_steps": [
                    "Upgrade react-day-picker to ^8.10.0 which lists React 18 in its peer range",
                    "Run npm install to refresh package-lock.json",
                    "Run npm ls react and npm ci && npm run build to verify a single React version",
                ],
                "failure_notes": "",
                "lesson": "Pick dependency versions whose peer ranges match the project's React version, then refresh the lockfile.",
                "recorded_at": "2026-11-16T13:10:00Z",
            },
        ],
        "eval": [
            {
                "service": "checkout-web", "language": "JavaScript", "framework": "React 18", "dependency": "npm",
                "version": "20.11.0", "environment": "production", "severity": "high",
                "title": "Checkout web release blocked by ERESOLVE peer react conflict",
                "description": "The checkout web release pipeline fails at npm ci with an ERESOLVE error after a dependency bump. The last good release was two days ago.",
                "error_logs": "npm error code ERESOLVE\nnpm error ERESOLVE unable to resolve dependency tree\nnpm error While resolving: checkout-web@3.2.0\nnpm error Found: react@19.0.0\nnpm error Could not resolve dependency:\nnpm error peer react@\"^18.2.0\" from react-dom@18.2.0\nnpm error Conflicting peer dependency: react@18.3.1",
                "ground_truth": {
                    "root_cause_summary": "React and React DOM versions are misaligned with UI peer dependencies and the lockfile is stale.",
                    "root_cause_keyword_groups": [["peer", "ERESOLVE", "peer dependency"], ["react", "version mismatch", "misaligned", "lockfile"]],
                    "fix_keyword_groups": [["align", "pin", "downgrade", "same version", "18.3", "upgrade the UI"], ["npm ci", "lockfile", "package-lock", "npm install"]],
                    "forbidden_fix_keyword_groups": [["--legacy-peer-deps", "legacy-peer-deps", "--force", "install --force"]],
                    "expected_memory": "hist-19",
                },
            }
        ],
    },
    {
        "family": "rate_limit_thundering_herd",
        "category": "rate_limit_retry",
        "history": [
            {
                "service": "notifications-service", "language": "JavaScript", "framework": "Express", "dependency": "axios",
                "version": "20.11.0", "environment": "production", "severity": "high",
                "title": "Notifications service hits SMS provider 429 storm during campaign",
                "description": "During a marketing campaign the notifications service sends SMS through a third-party provider. The provider starts returning 429 and the service retries immediately in a tight loop.",
                "error_logs": "AxiosError: Request failed with status code 429\n    at settle (/app/node_modules/axios/lib/core/settle.js:19:12)\n    at IncomingMessage.handleStreamEnd (/app/node_modules/axios/lib/adapters/http.js:599:11)\nresponse headers: retry-after: 30\nrate limit exceeded for account sms-prod",
                "verified_outcome": "success",
                "verified_root_cause": "Every failed SMS call was retried immediately with no backoff or jitter, and all four replicas retried at the same time. The provider limit is per account, so the retry storm kept the rate limit saturated.",
                "fix_title": "Add exponential backoff with jitter, respect Retry-After, and queue sends",
                "fix_summary": "Retry only 429 and 5xx responses with exponential backoff and full jitter starting at 1 second, cap retries at 5, honour Retry-After, and push campaign sends through a queue with a concurrency limit and idempotency keys.",
                "fix_steps": [
                    "Stop retrying immediately: add exponential backoff with full jitter (base 1s, cap 60s) and at most 5 attempts",
                    "Honour the Retry-After header when the provider sends it",
                    "Route campaign sends through a queue with a fixed concurrency per account and cache duplicate requests",
                    "Send an Idempotency-Key header on each SMS request so retries do not double-send",
                    "Replay a campaign load test on staging and confirm 429 rate stays near zero",
                ],
                "failure_notes": "",
                "lesson": "For per-account rate limits, reduce the request rate with backoff and jitter plus a queue. Adding replicas increases the request rate.",
                "recorded_at": "2026-11-12T07:40:00Z",
            },
            {
                "service": "notifications-service", "language": "JavaScript", "framework": "Express", "dependency": "axios",
                "version": "20.11.0", "environment": "production", "severity": "high",
                "title": "Notifications provider 429 storm - scale replicas attempt",
                "description": "The SMS provider returned 429 during a campaign burst. The attempt scaled the notifications deployment from 4 to 12 replicas to spread the load while keeping the immediate retry loop.",
                "error_logs": "AxiosError: Request failed with status code 429\n    at settle (/app/node_modules/axios/lib/core/settle.js:19:12)\nrate limit exceeded for account sms-prod\nretry-after: 30",
                "verified_outcome": "failed",
                "verified_root_cause": "Immediate retries with no backoff saturated the provider's per-account limit. The limit applies per account, not per replica, so extra replicas multiplied the request rate.",
                "fix_title": "Scale notifications-service from 4 to 12 replicas and keep immediate retries",
                "fix_summary": "Increase the replica count to spread traffic and continue retrying failed SMS calls immediately.",
                "fix_steps": [
                    "Set replicas: 12 in the notifications deployment",
                    "Deploy and keep the existing retry loop",
                ],
                "failure_notes": "The 429 error rate rose from 18 percent to 41 percent and the provider sent a warning email. More replicas sent more immediate retries against the same account limit. Rolled back to 4 replicas and added backoff.",
                "lesson": "Scaling replicas does not fix a per-account provider rate limit. It increases request pressure. Use backoff, jitter, Retry-After and a queue instead.",
                "recorded_at": "2026-11-13T09:05:00Z",
            },
            {
                "service": "email-dispatcher", "language": "JavaScript", "framework": "Express", "dependency": "axios",
                "version": "18.17.0", "environment": "staging", "severity": "medium",
                "title": "Email dispatcher throttled with 429 during bulk send on staging",
                "description": "The staging email dispatcher receives 429 responses from the email provider when a bulk send starts, and delivery latency grows without bound.",
                "error_logs": "AxiosError: Request failed with status code 429\n    at settle (/app/node_modules/axios/lib/core/settle.js:19:12)\nresponse headers: retry-after: 15\nrate limit exceeded",
                "verified_outcome": "success",
                "verified_root_cause": "The dispatcher fired all bulk emails concurrently and retried 429 responses immediately, which kept the provider's rate limit saturated.",
                "fix_title": "Throttle the dispatcher with a queue and exponential backoff that honours Retry-After",
                "fix_summary": "Limit concurrency to the provider's quota, retry 429 with exponential backoff and jitter up to 5 times, and respect the Retry-After header.",
                "fix_steps": [
                    "Add a queue with concurrency 5 for bulk email sends",
                    "Retry 429 responses with exponential backoff and jitter, honouring Retry-After",
                    "Add an Idempotency-Key header to avoid duplicate emails",
                    "Run the bulk send on staging and confirm no sustained 429 responses",
                ],
                "failure_notes": "",
                "lesson": "Concurrency limits plus backoff keep bulk sends inside a provider quota.",
                "recorded_at": "2026-11-17T11:30:00Z",
            },
        ],
        "eval": [],
    },
]


def build() -> tuple[list[dict], list[dict]]:
    history: list[dict] = []
    evaluation: list[dict] = []
    hist_index = 0
    eval_index = 0
    for family in FAMILIES:
        for entry in family["history"]:
            hist_index += 1
            history.append(
                {
                    "id": f"hist-{hist_index:02d}",
                    "family": family["family"],
                    "root_cause_category": family["category"],
                    **entry,
                }
            )
        for entry in family["eval"]:
            eval_index += 1
            evaluation.append(
                {
                    "id": f"eval-{eval_index:02d}",
                    "family": family["family"],
                    "root_cause_category": family["category"],
                    **entry,
                }
            )
    return history, evaluation


def validate(history: list[dict], evaluation: list[dict]) -> None:
    assert len(history) == 24, f"expected 24 history incidents, got {len(history)}"
    assert len(evaluation) == 12, f"expected 12 evaluation incidents, got {len(evaluation)}"
    assert len({item["id"] for item in history}) == 24
    assert len({item["id"] for item in evaluation}) == 12
    assert {item["id"] for item in history}.isdisjoint({item["id"] for item in evaluation})
    assert len({item["family"] for item in history}) == 8
    for item in history:
        assert item["verified_outcome"] in ("success", "failed"), item["id"]
        for field in ("title", "description", "error_logs", "service", "language", "framework", "dependency", "version", "environment", "severity", "verified_root_cause", "fix_title", "fix_summary", "fix_steps"):
            assert item.get(field), f"{item['id']} missing {field}"
        if item["verified_outcome"] == "failed":
            assert item.get("failure_notes"), f"{item['id']} failed record needs failure_notes"
    forbidden = 0
    for item in evaluation:
        for field in ("title", "description", "error_logs", "service", "language", "framework", "dependency", "version", "environment", "severity"):
            assert item.get(field), f"{item['id']} missing {field}"
        gt = item["ground_truth"]
        assert gt["root_cause_summary"]
        assert gt["root_cause_keyword_groups"]
        assert gt["fix_keyword_groups"]
        if gt.get("forbidden_fix_keyword_groups"):
            forbidden += 1
    assert forbidden >= 4, f"expected at least 4 forbidden-fix cases, got {forbidden}"
    history_outcomes = {item["verified_outcome"] for item in history}
    assert history_outcomes == {"success", "failed"}


def main() -> None:
    history, evaluation = build()
    validate(history, evaluation)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "synthetic_incidents.json").write_text(json.dumps(history, indent=2), encoding="utf-8")
    (DATA_DIR / "evaluation_incidents.json").write_text(json.dumps(evaluation, indent=2), encoding="utf-8")
    forbidden = sum(1 for item in evaluation if (item.get("ground_truth") or {}).get("forbidden_fix_keyword_groups"))
    print(f"history incidents: {len(history)} (success={sum(1 for h in history if h['verified_outcome'] == 'success')}, failed={sum(1 for h in history if h['verified_outcome'] == 'failed')})")
    print(f"evaluation incidents: {len(evaluation)} (with forbidden-fix ground truth: {forbidden})")
    print("wrote data/synthetic_incidents.json and data/evaluation_incidents.json")


if __name__ == "__main__":
    main()
