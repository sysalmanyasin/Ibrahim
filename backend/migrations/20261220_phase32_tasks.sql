-- Phase 3.2: tasks. Applied to the Ibrahim-AI Supabase project only.
-- Same pattern as the other tables: row level security on, no policies,
-- so only the backend (secret key) can read or write.
create table public.tasks (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.users(id),
  title text not null check (char_length(title) between 1 and 200),
  notes text check (char_length(notes) <= 2000),
  due_at timestamptz,
  status text not null default 'open' check (status in ('open', 'done')),
  created_at timestamptz not null default now(),
  completed_at timestamptz
);

create index tasks_user_status_created_idx
  on public.tasks (user_id, status, created_at desc);

alter table public.tasks enable row level security;
revoke all on public.tasks from anon, authenticated;
