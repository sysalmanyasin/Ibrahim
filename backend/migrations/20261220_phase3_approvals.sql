-- Phase 3: approvals. Applied to the Ibrahim-AI Supabase project only.
-- Same pattern as the Phase 2 tables: row level security on, no policies,
-- so only the backend (secret key) can read or write.
create table public.approvals (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.users(id),
  requested_device_id uuid references public.devices(id),
  decided_device_id uuid references public.devices(id),
  action_type text not null,
  payload jsonb not null,
  payload_hash text not null,
  risk text not null check (risk in ('moderate', 'high')),
  summary text not null,
  status text not null default 'pending'
    check (status in ('pending', 'executing', 'executed', 'failed', 'rejected', 'expired')),
  result jsonb,
  correlation_id uuid not null default gen_random_uuid(),
  created_at timestamptz not null default now(),
  expires_at timestamptz not null,
  decided_at timestamptz,
  executed_at timestamptz
);

create index approvals_user_status_created_idx
  on public.approvals (user_id, status, created_at desc);

alter table public.approvals enable row level security;
revoke all on public.approvals from anon, authenticated;
