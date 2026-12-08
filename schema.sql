-- Cold Call Screen: database schema (Supabase / Postgres)
-- Reconstructed from the columns the backend reads and writes.

create table if not exists stages (
    number        integer primary key,      -- 1 to 8
    name          text not null,
    purpose       text,
    prospects_say text[] not null default '{}',   -- what prospects tend to say
    taps          text[] not null default '{}'    -- quick-tap options for the caller
);

create table if not exists calls (
    id                 uuid primary key default gen_random_uuid(),
    prospect_name      text not null,
    company            text default '',
    started_at         timestamptz not null default now(),
    ended_at           timestamptz,
    outcome            text,
    current_stage      integer not null default 1,
    last_stage_reached integer not null default 0
);

create table if not exists stage_results (
    id             uuid primary key default gen_random_uuid(),
    call_id        uuid not null references calls(id) on delete cascade,
    stage          integer not null check (stage between 1 and 8),
    what_happened  text default '',
    prospect_words text default '',
    created_at     timestamptz not null default now()
);

create index if not exists stage_results_call_id_idx on stage_results (call_id);
