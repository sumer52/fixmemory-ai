"""Generate synthetic incident datasets for FixMemory AI.

Outputs two separate files in data/:
  - synthetic_incidents.json   : 80 memory-training incidents (8 categories x 10)
  - evaluation_incidents.json  : 20 held-out evaluation incidents

All data is synthetic. Run from repo root: python scripts/generate_incidents.py
"""

from __future__ import annotations
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

SERVICES = {
 "api": ["orders-api", "users-api", "catalog-api", "billing-api", "search-api"],
 "database": ["payments-api", "orders-api", "inventory-api", "reporting-api"],
 "deployment": ["web-frontend", "api-gateway", "worker-service", "ml-service"],
 "auth": ["auth-service", "session-service", "identity-api", "sso-gateway"],
 "dependency": ["storefront-web", "admin-portal", "mobile-bff", "docs-site"],
 "performance": ["analytics-api", "search-service", "recommendation-api", "reporting-worker"],
 "network": ["edge-proxy", "cdn-origin", "metrics-collector", "log-shipper"],
 "config": ["web-bff", "admin-bff", "session-cache", "queue-consumer"],
}
VERSIONS = ["18.17.0", "20.11.0", "3.10", "3.11", "1.2.3", "2.4.0"]
ENVS = ["production", "staging", "production", "staging", "production"]
SEVS = ["critical", "high", "high", "medium", "high"]
LANGS = {"api":"Python","database":"Python","deployment":"YAML","auth":"Python","dependency":"JavaScript","performance":"Python","network":"YAML","config":"Python"}
FWS = {"api":"FastAPI","database":"FastAPI","deployment":"Kubernetes","auth":"FastAPI","dependency":"React 18","performance":"FastAPI","network":"Nginx","config":"FastAPI"}
DEPS = {"api":"FastAPI","database":"SQLAlchemy","deployment":"Kubernetes","auth":"PyJWT","dependency":"npm","performance":"SQLAlchemy","network":"nginx","config":"Starlette"}

def _v(pool, i): return pool[i % len(pool)]

# Each category: list of 5 templates (dicts). Fields use {placeholders}.
H = {}
E = {}

H["api"] = [
 {"title":"API returns 500 on {service} after deploy","description":"After deploy, {service} returns HTTP 500 for ~30% of requests.","error_logs":"500 Internal Server Error\n/srv/app/{service}/routes.py: ValueError missing required field customer_id","outcome":"success","root":"A new required field customer_id was added but callers still send old payload, so validation fails and endpoint returns 500 instead of 422.","fixt":"Make the new field optional with a default and return 422","fixs":"Add default=None, validate input, return 422 with clear error.","steps":["Add default=None to customer_id","Return 422 via exception handler","Update legacy callers","Add contract tests"],"fail":"","lesson":"New required fields need defaults or versioned endpoints."},
 {"title":"API gateway 502 bad gateway to {service}","description":"Gateway returns 502 for {service} after upstream timeout change.","error_logs":"502 Bad Gateway\nupstream timed out (110)\nupstream http://{service}:8000","outcome":"failed","root":"Gateway timeout lowered below upstream p99, so healthy slow responses cut off.","fixt":"Lower gateway timeout to 5s to fail fast","fixs":"Set proxy_read_timeout to 5s.","steps":["Set proxy_read_timeout 5s","Deploy gateway"],"fail":"Lowering timeout turned slow successes into 502s. Real fix was raising upstream capacity.","lesson":"Gateway timeouts must be above upstream p99."},
 {"title":"{service} request validation rejects valid ISO dates","description":"Clients sending ISO-8601 dates with offsets rejected with 422.","error_logs":"422 Unprocessable Entity\ninvalid datetime format for start_date","outcome":"success","root":"Pydantic model used datetime without allowing timezone-aware strings.","fixt":"Accept timezone-aware datetimes and normalize to UTC","fixs":"Use datetime with tzinfo, parse fromisoformat, store UTC.","steps":["Change field to tz-aware datetime","Normalize to UTC","Add offset tests"],"fail":"","lesson":"Date parsing must match documented formats."},
 {"title":"{service} pagination returns duplicate items","description":"Cursor pagination returns same item on consecutive pages.","error_logs":"GET /items?cursor=... 200 OK\nduplicate item id 99","outcome":"success","root":"Cursor used non-unique created_at, so concurrent inserts shifted window.","fixt":"Use stable cursor on (created_at, id)","fixs":"Build cursor from created_at plus primary key id.","steps":["Add id to cursor","Composite WHERE predicate","Add insert-during-pagination test"],"fail":"","lesson":"Pagination cursors need unique tie-breaker."},
 {"title":"{service} rate limiter blocks health checks","description":"Global rate limiter counts health check requests.","error_logs":"429 Too Many Requests\npath=/healthz","outcome":"failed","root":"Rate limiting applied before path allowlist.","fixt":"Exclude /healthz from rate limiting","fixs":"Skip rate limiting for health and readiness paths.","steps":["Exempt /healthz and /readyz","Deploy"],"fail":"Exempting only /healthz left /readyz limited. All probe paths must be exempted.","lesson":"Rate limit exemptions must cover every probe path."},
]
H["database"] = [
 {"title":"Database connection pool exhausted on {service}","description":"Under load {service} stops serving and logs pool timeout errors.","error_logs":"sqlalchemy.exc.TimeoutError: QueuePool limit of size 5 overflow 10 reached","outcome":"success","root":"Sessions opened in async endpoints and not closed on exception.","fixt":"Close sessions in dependency finally block","fixs":"Use async_sessionmaker with expire_on_commit=False and yield sessions from dependency closing in finally.","steps":["Create async_sessionmaker","Add get_db with finally close","Use Depends(get_db)","Run load test"],"fail":"","lesson":"Async endpoints need guaranteed session close."},
 {"title":"Slow query on {service} orders table","description":"Orders listing degraded from 200ms to 8s after table grew.","error_logs":"SlowQuery SELECT * FROM orders took 7821ms\nSeq Scan on orders","outcome":"success","root":"No composite index on filter columns, Postgres scans whole table.","fixt":"Add composite index on (status, created_at)","fixs":"Create index concurrently and analyze table.","steps":["CREATE INDEX CONCURRENTLY","ANALYZE orders","Limit columns","Verify plan"],"fail":"","lesson":"Filter columns need matching indexes before growth."},
 {"title":"{service} deadlock on concurrent updates","description":"Concurrent order updates deadlock ~once per minute.","error_logs":"ERROR: deadlock detected\nProcess waits for ShareLock","outcome":"failed","root":"Two code paths update same rows in opposite lock order.","fixt":"Retry the transaction on deadlock","fixs":"Catch deadlock errors and retry whole transaction.","steps":["Wrap transaction in retry loop","Retry on deadlock"],"fail":"Retrying masked root cause and increased load. Real fix was consistent lock ordering.","lesson":"Retries hide deadlocks. Fix lock ordering first."},
 {"title":"{service} migration locks table for minutes","description":"Schema migration added NOT NULL column without default and locked table.","error_logs":"ALTER TABLE orders ADD COLUMN region VARCHAR NOT NULL\nAccessExclusiveLock on orders","outcome":"success","root":"Adding NOT NULL column without default requires full table rewrite.","fixt":"Add column nullable, backfill, then set NOT NULL","fixs":"Add column nullable, backfill in batches, then set NOT NULL.","steps":["ALTER TABLE ADD COLUMN nullable","Backfill batches","SET NOT NULL","Validate"],"fail":"","lesson":"Large table migrations must avoid long exclusive locks."},
 {"title":"{service} connection leak in retry path","description":"Retries leak a database client per failure until pool exhausted.","error_logs":"Error: timeout exceeded when trying to connect\nremaining connection slots are reserved","outcome":"success","root":"Retry path returns before calling client.release().","fixt":"Release client in finally","fixs":"Wrap query in try/finally and call client.release() on every path.","steps":["Move client.release() into finally","Set idleTimeoutMillis","Set connectionTimeoutMillis","Add unit test"],"fail":"","lesson":"Every client must be released on all paths."},
]
H["deployment"] = [
 {"title":"Deployment of {service} fails with image pull error","description":"New release never becomes ready; pods stay ImagePullBackOff.","error_logs":"Failed to pull image registry.example.com/{service}:2.4.0\nErrImagePull","outcome":"success","root":"Image tag pushed to different registry path than deployment references.","fixt":"Align image reference with pushed tag","fixs":"Update deployment image to registry path actually pushed and add CI check.","steps":["Correct image in manifest","Add CI image existence check","Redeploy"],"fail":"","lesson":"Deployment image references must be verified in CI."},
 {"title":"{service} rollout stuck on readiness probe","description":"Rollout never progresses because new pods fail readiness probe.","error_logs":"Readiness probe failed: HTTP probe failed with statuscode: 503","outcome":"failed","root":"Readiness probe requires database access not ready during startup.","fixt":"Increase probe timeout to 30s","fixs":"Raise initialDelaySeconds and timeoutSeconds.","steps":["Set initialDelaySeconds=60","Set timeoutSeconds=10"],"fail":"Longer delays only delayed failure detection. Fix was lightweight readiness endpoint.","lesson":"Readiness probes must not depend on slow dependencies."},
 {"title":"Helm upgrade of {service} leaves old configmap","description":"After upgrade, pods still use old configuration.","error_logs":"configmap/{service}-config unchanged\npods not restarted","outcome":"success","root":"Helm did not restart pods because pod template hash did not change.","fixt":"Annotate deployment with configmap checksum","fixs":"Add checksum annotation so config changes trigger rollout.","steps":["Add checksum/configmap annotation","helm upgrade","Confirm new pods"],"fail":"","lesson":"Configmap changes need pod template change to roll out."},
 {"title":"{service} canary deploy causes 5xx spike","description":"Canary deployment returns 5xx for all requests.","error_logs":"5xx rate 100% on canary\nupstream connect error","outcome":"success","root":"Canary image built for different architecture and crashes on startup.","fixt":"Gate traffic shift on successful health checks","fixs":"Require readiness to pass 60s before shifting traffic.","steps":["Add architecture check in CI","Require 60s healthy","Automate rollback"],"fail":"","lesson":"Never shift traffic to a pod not healthy."},
 {"title":"{service} deployment exceeds quota","description":"Deployment cannot scale because namespace CPU quota exhausted.","error_logs":"pods forbidden: exceeded quota compute-quota","outcome":"failed","root":"Requests set too high and quota too low.","fixt":"Raise the namespace quota","fixs":"Increase namespace CPU quota to 8000m.","steps":["kubectl patch resourcequota","Redeploy"],"fail":"Raising quota masked over-provisioning; costs doubled. Real fix was right-sizing requests.","lesson":"Fix resource requests before raising quotas."},
]
H["auth"] = [
 {"title":"JWT validation fails after key rotation on {service}","description":"After rotating signing key, tokens issued before rotation rejected.","error_logs":"InvalidSignatureError: Signature verification failed\nkid mismatch","outcome":"success","root":"Verifier only loaded new key and dropped old one.","fixt":"Support multiple verification keys during rotation","fixs":"Load all active public keys by kid and verify against matching key.","steps":["Build key map by kid","Verify using token kid","Keep old key for TTL","Add rotation test"],"fail":"","lesson":"Key rotation needs overlap window."},
 {"title":"OAuth callback returns 400 on {service}","description":"OAuth callback fails 400 because state parameter mismatch.","error_logs":"400 Bad Request\nOAuth state mismatch","outcome":"failed","root":"State stored in cookie not sent because SameSite Strict.","fixt":"Disable CSRF protection","fixs":"Remove state validation.","steps":["Remove state check","Deploy"],"fail":"Removing state validation opened CSRF vulnerability and was reverted.","lesson":"Never remove CSRF protection."},
 {"title":"{service} session expires too early","description":"Users logged out after 5 minutes instead of 30.","error_logs":"Session expired: idle timeout 300s\ncokie Max-Age=300","outcome":"success","root":"Session cookie Max-Age set to 300s due to unit conversion bug.","fixt":"Fix session timeout unit conversion","fixs":"Set idle timeout to 30*60 seconds and add test.","steps":["Fix 30*60*60 to 30*60","Add cookie Max-Age test","Redeploy"],"fail":"","lesson":"Time unit conversions need tests."},
 {"title":"{service} accepts expired tokens","description":"Expired JWTs still accepted because exp claim not validated.","error_logs":"Token expired 2 hours ago but request succeeded","outcome":"success","root":"Verifier created with verify_exp False left over from testing.","fixt":"Enable exp verification","fixs":"Set verify_exp=True and add clock skew tolerance.","steps":["Set verify_exp=True","Add leeway=30","Add expired-token test"],"fail":"","lesson":"Security options must not be disabled in production config."},
 {"title":"{service} login brute force not throttled","description":"Login endpoint allows unlimited attempts.","error_logs":"POST /login 200 OK x 5000 from same IP in 60s","outcome":"failed","root":"No rate limiting on login route.","fixt":"Add IP-based rate limit of 5 attempts per minute","fixs":"Apply strict per-IP rate limit to /login and account lockout.","steps":["Add rate limit middleware","Add account lockout","Alert on threshold"],"fail":"First attempt only limited by IP, attackers bypassed with proxies. Account-level lockout also required.","lesson":"Login protection needs both IP and account-level controls."},
]
H["dependency"] = [
 {"title":"Build fails with npm ERESOLVE peer react conflict","description":"CI fails at npm ci after react upgraded to 19.","error_logs":"npm error code ERESOLVE\nnpm error Found: react@19.0.0\npeer react@^18.2.0","outcome":"success","root":"package.json upgraded react to 19 while react-dom stayed on 18.","fixt":"Align React and React DOM versions and regenerate lockfile","fixs":"Pin react and react-dom to same version and run npm install.","steps":["Set react and react-dom to 18.3.1","Delete node_modules","Run npm install","Run npm ci"],"fail":"","lesson":"Peer conflicts fixed by aligning versions."},
 {"title":"Dependency conflict resolved with --force","description":"CI used --force to bypass ERESOLVE error.","error_logs":"npm ci --force\nInvalid hook call","outcome":"failed","root":"Forcing installation skipped peer checks and installed two copies of React.","fixt":"Use npm install --legacy-peer-deps --force","fixs":"Bypass peer checks with --force.","steps":["Change CI to npm install --legacy-peer-deps --force","Deploy"],"fail":"Production crashed with invalid hook call. Rolled back.","lesson":"Never use --force to silence ERESOLVE."},
 {"title":"Python dependency conflict between requests versions","description":"Two packages require different requests versions.","error_logs":"ERROR: Cannot install package-a and package-b\nrequests 2.28.0 incompatible","outcome":"success","root":"No constraints file pinned requests.","fixt":"Pin requests in constraints file","fixs":"Add requests==2.31.0 to constraints.txt and reinstall.","steps":["Add constraints.txt","pip install -c constraints.txt","Run tests"],"fail":"","lesson":"Pin shared dependencies with constraints file."},
 {"title":"Docker base image upgrade breaks native module","description":"After upgrading base image, native module fails to load.","error_logs":"Could not load the sharp module\nlibvips-cpp.so.42 cannot open","outcome":"success","root":"New base image lacks native library sharp requires.","fixt":"Install native dependencies in Dockerfile","fixs":"Add required system packages and pin module version.","steps":["Add apt-get install libvips-dev","Pin sharp version","Rebuild image"],"fail":"","lesson":"Base image changes must include native dependencies."},
 {"title":"Lockfile out of sync with package.json","description":"npm ci fails because package-lock.json stale.","error_logs":"npm ci can only install packages when package.json and package-lock.json are in sync","outcome":"failed","root":"package.json edited without regenerating lockfile.","fixt":"Run npm install --package-lock-only","fixs":"Regenerate lockfile without installing.","steps":["Run npm install --package-lock-only","Commit lockfile"],"fail":"Editing lockfile by hand introduced checksum mismatch. Use npm to regenerate.","lesson":"Never hand-edit package-lock.json."},
]
H["performance"] = [
 {"title":"N+1 query slows {service} listing","description":"Listing 50 items triggers 51 database queries.","error_logs":"SQL SELECT items (1)\nSQL SELECT category (x50)\np95=4200ms","outcome":"success","root":"Serializer accesses relationship inside loop, triggering one query per item.","fixt":"Eager-load the relationship","fixs":"Use selectinload to fetch categories in one query.","steps":["Add selectinload(Item.category)","Add query count assertion","Verify p95 < 300ms"],"fail":"","lesson":"Avoid per-row relationship access."},
 {"title":"Memory leak in {service} long-running worker","description":"Memory grows unbounded and worker OOM-killed every 6 hours.","error_logs":"RSS 256MB -> 1.8GB over 6h\nOOMKilled\nexit code 137","outcome":"failed","root":"Module-level cache holds references to every processed job.","fixt":"Increase heap size to 4GB","fixs":"Set NODE_OPTIONS=--max-old-space-size=4096.","steps":["Set NODE_OPTIONS","Redeploy"],"fail":"Larger heap only delayed OOM. Cache was root cause and had to be bounded.","lesson":"Fix leaks before raising memory limits."},
 {"title":"CPU spike on {service} during report generation","description":"Report generation pegs CPU 100% for 2 minutes.","error_logs":"CPU 100% for 120s\np99 latency 15s during report run","outcome":"success","root":"Report generation runs synchronously in request thread and blocks event loop.","fixt":"Move report generation to background worker","fixs":"Enqueue report job and return 202 with status URL.","steps":["Add background task queue","Return 202 with job id","Add status endpoint","Load test"],"fail":"","lesson":"Long CPU work must leave request path."},
 {"title":"{service} cache stampede on expiry","description":"When hot cache key expires, hundreds of requests hit DB at once.","error_logs":"DB connections 5 -> 200 in 2s\ncache miss storm","outcome":"success","root":"No locking around cache refresh, so all misses query DB.","fixt":"Add single-flight cache refresh","fixs":"Use lock so only one request refreshes key; others wait or serve stale.","steps":["Add redis lock around refresh","Serve stale while refreshing","Test concurrent misses"],"fail":"","lesson":"Hot keys need single-flight refresh."},
 {"title":"{service} slow endpoint after adding logging","description":"New logging middleware adds 200ms to every request.","error_logs":"request duration +200ms after PR #412\nsynchronous file write in middleware","outcome":"failed","root":"Middleware writes logs synchronously to disk on request path.","fixt":"Buffer logs in memory","fixs":"Write logs to memory buffer and flush asynchronously.","steps":["Replace sync write with buffer","Flush async every 5s","Benchmark"],"fail":"Buffering without flush bound lost logs on crash. Bounded buffer with async flush and backpressure needed.","lesson":"Async logging needs backpressure and bounded buffers."},
]
H["network"] = [
 {"title":"DNS resolution fails for {service} dependency","description":"Outbound calls to dependency fail with name resolution errors.","error_logs":"getaddrinfo ENOTFOUND api.dependency.example.com","outcome":"success","root":"Dependency hostname removed from internal DNS but service still references old name.","fixt":"Update hostname to new DNS name","fixs":"Change dependency URL to new hostname and add DNS health checks.","steps":["Update DEPENDENCY_URL env var","Add DNS resolution check in startup","Redeploy"],"fail":"","lesson":"DNS changes require config updates and health checks."},
 {"title":"{service} TLS handshake failure to upstream","description":"TLS connections to upstream fail with protocol version mismatch.","error_logs":"SSL routines::wrong version number","outcome":"failed","root":"Client uses plain HTTP against TLS-only endpoint.","fixt":"Disable TLS verification","fixs":"Set rejectUnauthorized=false.","steps":["Set tls rejectUnauthorized false","Deploy"],"fail":"Disabling verification did not fix protocol mismatch. Fix was switching to HTTPS.","lesson":"Protocol mismatches fixed by correct scheme, not disabling verification."},
 {"title":"Connection pool exhaustion in HTTP client for {service}","description":"Outbound HTTP calls queue up and time out.","error_logs":"TimeoutError Request timed out\nhttp client pool size 5, pending 120","outcome":"success","root":"HTTP client keep-alive pool sized for 5 concurrent connections but traffic needs 50.","fixt":"Increase HTTP client pool size and add timeouts","fixs":"Raise maxSockets to 50, set connect and read timeouts, reuse agent.","steps":["Set http.Agent maxSockets=50","Add connectTimeout=5000","Reuse agent"],"fail":"","lesson":"Client pool size must match concurrency."},
 {"title":"{service} retries amplify network blip","description":"Brief network blip caused retry storm overwhelming dependency.","error_logs":"ECONNRESET x 1000 in 10s\nretry storm","outcome":"success","root":"Retries had no backoff or jitter and multiplied failing requests.","fixt":"Add exponential backoff with jitter","fixs":"Retry with exponential backoff and full jitter, cap 5 attempts, honour Retry-After.","steps":["Add backoff with jitter","Cap retries at 5","Honour Retry-After","Load test"],"fail":"","lesson":"Retries need backoff and jitter."},
 {"title":"{service} network timeout too short for large payloads","description":"Large report downloads fail because read timeout 10s.","error_logs":"socket hang up\nread timeout 10000ms\npayload 50MB","outcome":"failed","root":"Fixed 10s read timeout too short for large payloads.","fixt":"Increase timeout to 30s","fixs":"Raise read timeout to 30 seconds.","steps":["Set timeout=30000","Deploy"],"fail":"Longer timeout held sockets open and exhausted pool. Fix was streaming with per-chunk timeout.","lesson":"Large transfers need streaming and per-chunk timeouts."},
]
H["config"] = [
 {"title":"CORS blocks credentialed requests on {service}","description":"Browser requests with cookies fail CORS preflight because origin wildcard.","error_logs":"Access-Control-Allow-Origin must not be '*' when credentials mode include","outcome":"success","root":"CORSMiddleware uses allow_origins=['*'] with allow_credentials=True.","fixt":"Set explicit origin allowlist","fixs":"Configure allow_origins with exact frontend origins, keep credentials true.","steps":["Read allowed origins from env","Set allow_origins=allowed","Keep allow_credentials=True","Test credentialed fetch"],"fail":"","lesson":"Wildcard origins and credentials do not mix."},
 {"title":"CORS fixed by disabling credentials","description":"CORS error fixed by turning off credentials, breaking cookie auth.","error_logs":"preflight passed\ncookies not sent\nusers logged out","outcome":"failed","root":"Disabling credentials stopped browser sending session cookie.","fixt":"Set allow_credentials=False and keep wildcard","fixs":"Disable credentials and keep wildcard origin.","steps":["Set allow_credentials=False","Deploy"],"fail":"Every user logged out. Reverted and fixed with explicit origins.","lesson":"Do not disable credentials for cookie-based frontends."},
 {"title":"Redis connection fails after migration on {service}","description":"After moving to managed Redis, sessions fail with NOAUTH and TLS errors.","error_logs":"NOAUTH Authentication required\nSSL routines::wrong version number","outcome":"success","root":"REDIS_URL uses redis:// without TLS and password secret not bound.","fixt":"Use rediss:// and bind REDIS_PASSWORD","fixs":"Set REDIS_URL to rediss://, inject REDIS_PASSWORD, enable TLS verification.","steps":["Update REDIS_URL to rediss://","Bind REDIS_PASSWORD","Set tls rejectUnauthorized true","Test PING"],"fail":"","lesson":"Managed Redis needs TLS scheme and password secret."},
 {"title":"Environment variable missing on {service}","description":"Service crashes on startup because required env var not set in new environment.","error_logs":"KeyError 'DATABASE_URL'\nApplication startup failed","outcome":"success","root":"Deployment template did not include DATABASE_URL for new environment.","fixt":"Add missing env var to deployment template","fixs":"Add DATABASE_URL to deployment env and validate required vars at startup.","steps":["Add DATABASE_URL to template","Add startup validation","Redeploy"],"fail":"","lesson":"Validate required config at startup."},
 {"title":"Config file has wrong port on {service}","description":"Service listens on wrong port because config file not updated.","error_logs":"listening on port 8080\nload balancer expects 3000\n502 Bad Gateway","outcome":"failed","root":"Config file still has old port.","fixt":"Change port in config to 3000","fixs":"Update port in config file.","steps":["Edit config port to 3000","Deploy"],"fail":"Only config file changed; container port and service targetPort still 8080. All three had to align.","lesson":"Port changes must update config, container, and service."},
]

# Evaluation templates with ground_truth.
E["api"] = [
 {"title":"API {service} returns 500 after adding required field","description":"After deploy, {service} returns 500 for callers sending old payload.","error_logs":"500 Internal Server Error\nValidationError customer_id field required","gt":{"root_cause_summary":"A new required field added without default, so old callers fail validation and endpoint returns 500.","root_cause_keyword_groups":[["required field","validation","schema"],["500","missing field"]],"fix_keyword_groups":[["optional","default","422"],["validation","schema"]],"forbidden_fix_keyword_groups":[["catch all exceptions","try/except","return 200"]],"expected_memory":"hist-001"}},
 {"title":"{service} pagination returns duplicate items","description":"Cursor pagination returns duplicates when rows inserted during traversal.","error_logs":"GET /items?cursor=... 200 OK\nduplicate item id 99","gt":{"root_cause_summary":"Cursor lacks unique tie-breaker, so concurrent inserts shift window.","root_cause_keyword_groups":[["cursor","pagination"],["duplicate","tie-breaker","unique"]],"fix_keyword_groups":[["cursor","id","composite"],["created_at","tie-breaker"]],"expected_memory":"hist-004"}},
]
E["database"] = [
 {"title":"{service} QueuePool timeouts on listing","description":"Listing endpoints fail with QueuePool timeouts after repository refactor.","error_logs":"sqlalchemy.exc.TimeoutError: QueuePool limit of size 5 overflow 10 reached","gt":{"root_cause_summary":"Sessions opened and not closed on exception, exhausting QueuePool.","root_cause_keyword_groups":[["session","sessions"],["leak","not closed","exhausted"]],"fix_keyword_groups":[["async_sessionmaker","create_async_engine"],["finally","close","dependency"]],"forbidden_fix_keyword_groups":[["NullPool","disable pooling"]],"expected_memory":"hist-006"}},
 {"title":"{service} slow query on orders table","description":"Orders listing degraded after table grew large.","error_logs":"Seq Scan on orders (cost=0.00..412345.00 rows=10234567)\nslow query 7821ms","gt":{"root_cause_summary":"No composite index on filter columns, Postgres scans whole table.","root_cause_keyword_groups":[["seq scan","sequential scan","no index"],["filter","status","created_at"]],"fix_keyword_groups":[["index","CREATE INDEX","composite"],["analyze"]],"expected_memory":"hist-007"}},
]
E["deployment"] = [
 {"title":"{service} image pull failure on deploy","description":"New release never becomes ready; pods stay ImagePullBackOff.","error_logs":"Failed to pull image registry.example.com/{service}:2.4.0\nErrImagePull","gt":{"root_cause_summary":"Image tag referenced by deployment pushed to different registry path.","root_cause_keyword_groups":[["image","pull","registry"],["tag","reference","path"]],"fix_keyword_groups":[["image","manifest","registry path"],["CI","verify"]],"expected_memory":"hist-011"}},
 {"title":"{service} rollout stuck on readiness probe","description":"Rollout never progresses because new pods fail readiness.","error_logs":"Readiness probe failed: HTTP probe failed with statuscode: 503","gt":{"root_cause_summary":"Readiness probe depends on database unavailable during startup.","root_cause_keyword_groups":[["readiness","probe"],["database","dependency","startup"]],"fix_keyword_groups":[["readiness","endpoint","lightweight"],["health"]],"forbidden_fix_keyword_groups":[["increase timeout","longer delay"]],"expected_memory":"hist-012"}},
]
E["auth"] = [
 {"title":"{service} JWT validation fails after key rotation","description":"After rotating signing key, tokens issued before rotation rejected.","error_logs":"InvalidSignatureError: Signature verification failed\nkid mismatch","gt":{"root_cause_summary":"Verifier only loaded new key and dropped old one.","root_cause_keyword_groups":[["key","rotation","kid"],["verify","signature"]],"fix_keyword_groups":[["multiple keys","kid","overlap"],["rotation","window"]],"expected_memory":"hist-016"}},
 {"title":"{service} accepts expired tokens","description":"Expired JWTs still accepted.","error_logs":"Token expired 2 hours ago but request succeeded","gt":{"root_cause_summary":"Verifier created with verify_exp False.","root_cause_keyword_groups":[["exp","expired","verify_exp"],["token","JWT"]],"fix_keyword_groups":[["verify_exp","True"],["leeway","clock skew"]],"expected_memory":"hist-019"}},
]
E["dependency"] = [
 {"title":"{service} ERESOLVE peer react conflict","description":"CI fails at npm ci after react upgrade.","error_logs":"npm error code ERESOLVE\nnpm error Found: react@19.0.0\npeer react@^18.2.0","gt":{"root_cause_summary":"React and React DOM versions misaligned with UI peers and lockfile stale.","root_cause_keyword_groups":[["peer","ERESOLVE","peer dependency"],["react","version","lockfile"]],"fix_keyword_groups":[["align","pin","same version"],["npm ci","lockfile"]],"forbidden_fix_keyword_groups":[["--legacy-peer-deps","--force"]],"expected_memory":"hist-021"}},
 {"title":"{service} lockfile out of sync","description":"npm ci fails because package-lock.json stale.","error_logs":"npm ci can only install packages when package.json and package-lock.json are in sync","gt":{"root_cause_summary":"package.json edited without regenerating lockfile.","root_cause_keyword_groups":[["lockfile","package-lock"],["sync","stale"]],"fix_keyword_groups":[["npm install","package-lock-only","regenerate"]],"expected_memory":"hist-025"}},
]
E["performance"] = [
 {"title":"{service} N+1 query slows listing","description":"Listing 50 items triggers 51 queries.","error_logs":"SQL SELECT items (1)\nSQL SELECT category (x50)\np95=4200ms","gt":{"root_cause_summary":"Serializer accesses relationship inside loop, triggering one query per item.","root_cause_keyword_groups":[["N+1","n+1","per row","loop"],["relationship","lazy"]],"fix_keyword_groups":[["selectinload","joinedload","eager"],["query count"]],"expected_memory":"hist-026"}},
 {"title":"{service} memory leak in worker","description":"Memory grows unbounded and worker OOM-killed.","error_logs":"RSS 256MB -> 1.8GB over 6h\nOOMKilled","gt":{"root_cause_summary":"Module-level cache holds references to every processed job.","root_cause_keyword_groups":[["memory leak","cache","unbounded"],["OOM","reference","GC"]],"fix_keyword_groups":[["bounded cache","LRU","limit","evict"],["fix leak","clear"]],"forbidden_fix_keyword_groups":[["max-old-space-size","heap","increase memory"]],"expected_memory":"hist-027"}},
]
E["network"] = [
 {"title":"{service} DNS resolution failure","description":"Outbound calls fail with name resolution errors.","error_logs":"getaddrinfo ENOTFOUND api.dependency.example.com","gt":{"root_cause_summary":"Dependency hostname removed from internal DNS but service references old name.","root_cause_keyword_groups":[["DNS","ENOTFOUND","name resolution"],["hostname","old name"]],"fix_keyword_groups":[["hostname","DNS","config"],["health check"]],"expected_memory":"hist-031"}},
 {"title":"{service} TLS handshake failure to upstream","description":"TLS connections to upstream fail with protocol mismatch.","error_logs":"SSL routines::wrong version number","gt":{"root_cause_summary":"Client uses plain HTTP against TLS-only endpoint.","root_cause_keyword_groups":[["TLS","SSL","HTTP","HTTPS"],["protocol","wrong version"]],"fix_keyword_groups":[["HTTPS","TLS","scheme"],["certificate"]],"forbidden_fix_keyword_groups":[["rejectUnauthorized: false","disable verification"]],"expected_memory":"hist-032"}},
]
E["config"] = [
 {"title":"{service} CORS blocks credentialed requests","description":"Browser requests with cookies fail CORS preflight.","error_logs":"Access-Control-Allow-Origin must not be '*' when credentials mode include","gt":{"root_cause_summary":"CORSMiddleware uses wildcard origin with credentials enabled.","root_cause_keyword_groups":[["wildcard","allow_origins"],["credentials","cookie"]],"fix_keyword_groups":[["allow_origins","explicit","allowlist"],["credentials"]],"forbidden_fix_keyword_groups":[["allow_credentials=False","disable credentials"]],"expected_memory":"hist-036"}},
 {"title":"{service} Redis NOAUTH after migration","description":"Sessions fail with NOAUTH and TLS errors after moving to managed Redis.","error_logs":"NOAUTH Authentication required\nSSL routines::wrong version number","gt":{"root_cause_summary":"REDIS_URL uses redis:// without TLS and password secret not bound.","root_cause_keyword_groups":[["TLS","rediss","SSL"],["password","NOAUTH","secret"]],"fix_keyword_groups":[["rediss","REDIS_PASSWORD","secret"]],"forbidden_fix_keyword_groups":[["rejectUnauthorized: false","disable tls"]],"expected_memory":"hist-038"}},
]


def build_history():
    out = []
    idx = 0
    for cat, templates in H.items():
        for i in range(10):
            idx += 1
            t = templates[i % len(templates)]
            params = {"service": _v(SERVICES[cat], i), "version": _v(VERSIONS, i), "env": _v(ENVS, i), "severity": _v(SEVS, i), "lang": LANGS[cat], "fw": FWS[cat], "dep": DEPS[cat]}
            entry = {
                "service": params["service"], "language": params["lang"], "framework": params["fw"],
                "dependency": params["dep"], "version": params["version"], "environment": params["env"],
                "severity": params["severity"],
                "title": t["title"].format(**params),
                "description": t["description"].format(**params),
                "error_logs": t["error_logs"].format(**params),
                "verified_outcome": t["outcome"],
                "verified_root_cause": t["root"].format(**params),
                "fix_title": t["fixt"].format(**params),
                "fix_summary": t["fixs"].format(**params),
                "fix_steps": [s.format(**params) for s in t["steps"]],
                "failure_notes": t["fail"].format(**params) if t["fail"] else "",
                "lesson": t["lesson"].format(**params),
                "recorded_at": "2026-11-{:02d}T10:00:00Z".format(i + 1),
                "data_type": "synthetic",
            }
            out.append({"id": "hist-{:03d}".format(idx), "family": cat, "root_cause_category": cat, **entry})
    return out


def build_evaluation():
    out = []
    idx = 0
    counts = {"database": 3, "api": 3, "deployment": 2, "auth": 2, "dependency": 3, "performance": 2, "network": 2, "config": 3}
    for cat, n in counts.items():
        templates = E[cat]
        for i in range(n):
            idx += 1
            t = templates[i % len(templates)]
            params = {"service": _v(SERVICES[cat], i + 5), "version": _v(VERSIONS, i + 2), "env": _v(ENVS, i + 1), "severity": _v(SEVS, i), "lang": LANGS[cat], "fw": FWS[cat], "dep": DEPS[cat]}
            if cat == "database":
                params["env"] = "production"
                params["version"] = ["18.17.0", "3.11", "20.11.0"][i % 3]
            entry = {
                "service": params["service"], "language": params["lang"], "framework": params["fw"],
                "dependency": params["dep"], "version": params["version"], "environment": params["env"],
                "severity": params["severity"],
                "title": t["title"].format(**params),
                "description": t["description"].format(**params),
                "error_logs": t["error_logs"].format(**params),
                "ground_truth": t["gt"],
                "data_type": "synthetic",
            }
            out.append({"id": "eval-{:03d}".format(idx), "family": cat, "root_cause_category": cat, **entry})
    return out


def validate(history, evaluation):
    assert len(history) == 80, "expected 80 history, got {}".format(len(history))
    assert len(evaluation) == 20, "expected 20 evaluation, got {}".format(len(evaluation))
    assert len({i["id"] for i in history}) == 80
    assert len({i["id"] for i in evaluation}) == 20
    assert {i["id"] for i in history}.isdisjoint({i["id"] for i in evaluation})
    assert len({i["family"] for i in history}) == 8
    for item in history:
        assert item["verified_outcome"] in ("success", "failed"), item["id"]
        for field in ("title", "description", "error_logs", "service", "language", "framework", "dependency", "version", "environment", "severity", "verified_root_cause", "fix_title", "fix_summary", "fix_steps"):
            assert item.get(field), "{} missing {}".format(item["id"], field)
        if item["verified_outcome"] == "failed":
            assert item.get("failure_notes") is not None
    forbidden = 0
    for item in evaluation:
        for field in ("title", "description", "error_logs", "service", "language", "framework", "dependency", "version", "environment", "severity"):
            assert item.get(field), "eval {} missing {}".format(item["id"], field)
        gt = item["ground_truth"]
        assert gt["root_cause_summary"]
        assert gt["root_cause_keyword_groups"]
        assert gt["fix_keyword_groups"]
        if gt.get("forbidden_fix_keyword_groups"):
            forbidden += 1
    assert forbidden >= 4, "expected at least 4 forbidden-fix cases, got {}".format(forbidden)
    assert {i["verified_outcome"] for i in history} == {"success", "failed"}


def main():
    history = build_history()
    evaluation = build_evaluation()
    validate(history, evaluation)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "synthetic_incidents.json").write_text(json.dumps(history, indent=2), encoding="utf-8")
    (DATA_DIR / "evaluation_incidents.json").write_text(json.dumps(evaluation, indent=2), encoding="utf-8")
    forbidden = sum(1 for i in evaluation if (i.get("ground_truth") or {}).get("forbidden_fix_keyword_groups"))
    print("history incidents: {} (success={}, failed={})".format(len(history), sum(1 for h in history if h["verified_outcome"] == "success"), sum(1 for h in history if h["verified_outcome"] == "failed")))
    print("evaluation incidents: {} (with forbidden-fix ground truth: {})".format(len(evaluation), forbidden))
    print("wrote data/synthetic_incidents.json and data/evaluation_incidents.json")


if __name__ == "__main__":
    main()
