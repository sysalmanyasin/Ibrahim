-- Phase 6.2. Apply to Ibrahim-AI (owner's approval) BEFORE merging the code.
alter table public.reminders add column if not exists notified_at timestamptz;
-- Reminders already past must not all arrive at once.
update public.reminders set notified_at = now() where notified_at is null and remind_at <= now();

-- The secret the scheduler sends. Generated here; never written in the code or a chat.
create table if not exists public.job_secrets (name text primary key, secret text not null);
alter table public.job_secrets enable row level security;
revoke all on public.job_secrets from anon, authenticated;
insert into public.job_secrets (name, secret)
values ('due_reminders', replace(gen_random_uuid()::text || gen_random_uuid()::text, '-', ''))
on conflict (name) do nothing;
