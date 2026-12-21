-- Phase 2: core tables (users, devices, conversations, messages, audit_events).
-- Applied to the Ibrahim-AI Supabase project on 19 Dec 2026 (migration version 20261219113229).
-- Text recovered unchanged from Supabase's own migration history on 21 Dec 2026.
-- Row level security on, no policies: only the backend (secret key) can read or write.
-- audit_events is append-only: the database itself refuses UPDATE, DELETE and TRUNCATE.
create table public.users (
  id uuid primary key default gen_random_uuid(),
  display_name text not null,
  created_at timestamptz not null default now()
);

create table public.devices (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.users(id) on delete cascade,
  device_name text not null,
  registered_at timestamptz not null default now(),
  revoked_at timestamptz
);

create table public.conversations (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.users(id) on delete cascade,
  title text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table public.messages (
  id bigint generated always as identity primary key,
  conversation_id uuid not null references public.conversations(id) on delete cascade,
  role text not null check (role in ('user','assistant')),
  content text not null,
  created_at timestamptz not null default now()
);
create index messages_conv_idx on public.messages (conversation_id, created_at);

create table public.audit_events (
  id bigint generated always as identity primary key,
  user_id uuid references public.users(id),
  device_id uuid references public.devices(id),
  event_type text not null,
  detail jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create function public.audit_events_no_change()
returns trigger language plpgsql set search_path = '' as $$
begin
  raise exception 'audit_events is append-only';
end;
$$;

create trigger audit_events_block_row_changes
  before update or delete on public.audit_events
  for each row execute function public.audit_events_no_change();

create trigger audit_events_block_truncate
  before truncate on public.audit_events
  for each statement execute function public.audit_events_no_change();

alter table public.users enable row level security;
alter table public.devices enable row level security;
alter table public.conversations enable row level security;
alter table public.messages enable row level security;
alter table public.audit_events enable row level security;

revoke all on all tables in schema public from anon, authenticated;
