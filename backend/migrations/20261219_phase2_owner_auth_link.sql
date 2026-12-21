-- Phase 2: link the single owner to Supabase Auth, and add refresh-token columns to devices.
-- Applied to the Ibrahim-AI Supabase project on 19 Dec 2026 (migration version 20261219141131).
-- Recovered from Supabase's migration history on 21 Dec 2026, with ONE change for the public
-- repository: the one-time data step that wrote the owner's Supabase Auth user id into the
-- existing owner row is shown as a comment instead of being run. A fresh database has no
-- users row yet, so this file runs cleanly on an empty table. After a restore, insert the
-- single owner row with that auth user id (the roadmap's Phase 7 covers the full restore).
--
--   update public.users
--     set auth_user_id = '<owner Supabase Auth user id>', display_name = 'Owner';

alter table public.users
  add column auth_user_id uuid unique references auth.users(id);

alter table public.users alter column auth_user_id set not null;

create unique index users_single_owner on public.users ((true));

alter table public.devices
  add column refresh_token_hash text,
  add column refresh_expires_at timestamptz,
  add column last_seen_at timestamptz;

create unique index devices_refresh_hash_idx
  on public.devices (refresh_token_hash)
  where refresh_token_hash is not null;
