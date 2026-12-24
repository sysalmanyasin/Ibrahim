-- Phase 6.1: where to send notifications, one subscription per signed-in device.
-- Apply to the Ibrahim-AI Supabase project (with the owner's approval) BEFORE merging the
-- code that uses it. The devices table already has row level security on and no policies.
alter table public.devices add column if not exists push_subscription jsonb;
