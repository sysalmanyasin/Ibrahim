-- Phase 3.1: reminders. Applied to the Ibrahim-AI Supabase project only.
-- Same pattern as the other tables: row level security on, no policies,
-- so only the backend (secret key) can read or write.
create table public.reminders (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.users(id),
  text text not null check (char_length(text) between 1 and 300),
  remind_at timestamptz not null,
  status text not null default 'pending' check (status in ('pending', 'cancelled')),
  created_at timestamptz not null default now()
);

create index reminders_user_status_time_idx
  on public.reminders (user_id, status, remind_at);

alter table public.reminders enable row level security;
revoke all on public.reminders from anon, authenticated;
