-- FixMemory AI schema. Uses the existing Supabase project with a fixmemory_ prefix.
-- RLS is enabled on every table and no public policies exist.
-- Only the backend service role key may read or write these tables.

create table if not exists public.fixmemory_incidents (
  id uuid primary key,
  created_at timestamptz not null default now(),
  title text not null,
  description text not null default '',
  error_logs text not null default '',
  service text not null,
  language text not null default '',
  framework text not null default '',
  dependency text not null default '',
  version text not null default '',
  environment text not null,
  severity text not null,
  reporter text not null default '',
  redacted_count integer not null default 0,
  status text not null default 'open',
  raw jsonb not null default '{}'::jsonb
);
create index if not exists fixmemory_incidents_created_at_idx on public.fixmemory_incidents (created_at desc);

create table if not exists public.fixmemory_analyses (
  id uuid primary key,
  incident_id uuid not null references public.fixmemory_incidents(id) on delete cascade,
  created_at timestamptz not null default now(),
  mode text not null,
  use_memory boolean not null default true,
  root_cause_category text not null default '',
  confidence double precision,
  evidence_count integer not null default 0,
  guardrail_triggered boolean not null default false,
  model text not null default '',
  latency_ms integer not null default 0,
  result jsonb not null default '{}'::jsonb
);
create index if not exists fixmemory_analyses_incident_idx on public.fixmemory_analyses (incident_id);
create index if not exists fixmemory_analyses_created_at_idx on public.fixmemory_analyses (created_at desc);

create table if not exists public.fixmemory_feedback (
  id uuid primary key,
  incident_id uuid not null references public.fixmemory_incidents(id) on delete cascade,
  analysis_id uuid references public.fixmemory_analyses(id) on delete set null,
  created_at timestamptz not null default now(),
  outcome text not null,
  verified boolean not null default false,
  applied_fix text not null default '',
  notes text not null default '',
  developer text not null default '',
  hindsight_synced boolean not null default false,
  hindsight_document_id text,
  sync_error text,
  retain_usage jsonb
);
create index if not exists fixmemory_feedback_incident_idx on public.fixmemory_feedback (incident_id);
create index if not exists fixmemory_feedback_created_at_idx on public.fixmemory_feedback (created_at desc);

create table if not exists public.fixmemory_memory_events (
  id uuid primary key,
  feedback_id uuid references public.fixmemory_feedback(id) on delete set null,
  incident_id uuid,
  created_at timestamptz not null default now(),
  event_type text not null,
  document_id text,
  content text,
  metadata jsonb not null default '{}'::jsonb,
  status text not null,
  error text
);
create index if not exists fixmemory_memory_events_created_at_idx on public.fixmemory_memory_events (created_at desc);
create index if not exists fixmemory_memory_events_feedback_idx on public.fixmemory_memory_events (feedback_id);

create table if not exists public.fixmemory_pattern_reports (
  id uuid primary key,
  created_at timestamptz not null default now(),
  report jsonb not null default '{}'::jsonb
);

create table if not exists public.fixmemory_benchmark_runs (
  id uuid primary key,
  created_at timestamptz not null default now(),
  config jsonb not null default '{}'::jsonb,
  summary jsonb not null default '{}'::jsonb,
  results jsonb not null default '[]'::jsonb
);

alter table public.fixmemory_incidents enable row level security;
alter table public.fixmemory_analyses enable row level security;
alter table public.fixmemory_feedback enable row level security;
alter table public.fixmemory_memory_events enable row level security;
alter table public.fixmemory_pattern_reports enable row level security;
alter table public.fixmemory_benchmark_runs enable row level security;

revoke all on public.fixmemory_incidents from anon, authenticated;
revoke all on public.fixmemory_analyses from anon, authenticated;
revoke all on public.fixmemory_feedback from anon, authenticated;
revoke all on public.fixmemory_memory_events from anon, authenticated;
revoke all on public.fixmemory_pattern_reports from anon, authenticated;
revoke all on public.fixmemory_benchmark_runs from anon, authenticated;
