-- Phase 4: categories for history. Already applied to Ibrahim-AI, 23 Dec 2026.
alter table public.conversations
  add column category text check (category in ('Work','Family','Personal','Learning','Other')),
  add column category_by_owner boolean not null default false;
