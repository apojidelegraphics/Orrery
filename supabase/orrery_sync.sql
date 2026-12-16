-- Orrery (Apoji Instruments): settings that follow a signed-in Nexus account, and an opt-in phone connection.
-- Run once in the Nexus Supabase project (SQL editor). Owner-only through row level security.
create table if not exists public.orrery_sync (
  user_id uuid primary key references auth.users(id) on delete cascade,
  settings jsonb not null default '{}'::jsonb,
  phone jsonb,
  device text,
  updated_at timestamptz not null default now()
);
alter table public.orrery_sync enable row level security;
drop policy if exists "orrery_sync own read" on public.orrery_sync;
drop policy if exists "orrery_sync own insert" on public.orrery_sync;
drop policy if exists "orrery_sync own update" on public.orrery_sync;
drop policy if exists "orrery_sync own delete" on public.orrery_sync;
create policy "orrery_sync own read" on public.orrery_sync for select to authenticated using (auth.uid() = user_id);
create policy "orrery_sync own insert" on public.orrery_sync for insert to authenticated with check (auth.uid() = user_id);
create policy "orrery_sync own update" on public.orrery_sync for update to authenticated using (auth.uid() = user_id) with check (auth.uid() = user_id);
create policy "orrery_sync own delete" on public.orrery_sync for delete to authenticated using (auth.uid() = user_id);
revoke all on public.orrery_sync from anon;
grant select, insert, update, delete on public.orrery_sync to authenticated;
comment on table public.orrery_sync is 'Orrery desktop app: per-user synced settings and an optional phone connection. Owner-only via RLS.';
