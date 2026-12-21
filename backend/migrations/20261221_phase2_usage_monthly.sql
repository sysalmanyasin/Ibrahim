-- Phase 2.1: monthly usage counter, one row per owner per UTC month.
-- Apply this to the Ibrahim-AI Supabase project (with the owner's approval) before running a
-- backend version that reads usage_monthly. The roadmap records when that was done.
-- Same pattern as the other tables: row level security on, no policies,
-- so only the backend (secret key) can read or write.
create table public.usage_monthly (
  user_id uuid not null references public.users(id) on delete cascade,
  month text not null check (month ~ '^[0-9]{4}-(0[1-9]|1[0-2])$'),
  requests integer not null default 0 check (requests >= 0),
  tokens bigint not null default 0 check (tokens >= 0),
  updated_at timestamptz not null default now(),
  primary key (user_id, month)
);

alter table public.usage_monthly enable row level security;
revoke all on public.usage_monthly from anon, authenticated;
