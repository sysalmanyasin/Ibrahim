-- Phase 6.2. Apply AFTER the code is live: it starts calling the server every 5 minutes.
-- To stop: select cron.unschedule('ibrahim-due-reminders');
create extension if not exists pg_cron;
create extension if not exists pg_net;
select cron.schedule('ibrahim-due-reminders', '*/5 * * * *', $$
  select net.http_post(
    url := 'https://ibrahim-backend.onrender.com/jobs/due-reminders',
    headers := jsonb_build_object('Content-Type', 'application/json', 'X-Job-Secret',
      (select secret from public.job_secrets where name = 'due_reminders')),
    body := '{}'::jsonb,
    timeout_milliseconds := 60000)
$$);
