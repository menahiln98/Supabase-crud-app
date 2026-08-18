-- =====================================================================
-- Supabase File Storage + CRUD App — Database Schema & RLS Policies
-- Run this in: Supabase Dashboard -> SQL Editor -> New query -> Run
-- =====================================================================

-- ---------------------------------------------------------------------
-- 1. METADATA TABLE
-- ---------------------------------------------------------------------
-- Stores one row per uploaded file. `user_id` ties each row to the
-- Supabase Auth user who owns it, which is what our RLS policies key on.

create table if not exists public.files (
    id            uuid primary key default gen_random_uuid(),
    user_id       uuid not null default auth.uid() references auth.users(id) on delete cascade,
    filename      text not null,
    storage_path  text not null unique,       -- path inside the storage bucket
    content_type  text,
    size_bytes    bigint,
    checksum      text,                       -- e.g. sha256, filled in by the Edge Function
    is_validated  boolean not null default false,  -- flipped to true by the Edge Function
    metadata      jsonb not null default '{}'::jsonb, -- free-form extra metadata
    created_at    timestamptz not null default now(),
    updated_at    timestamptz not null default now()
);

-- Keep `updated_at` fresh on every UPDATE
create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

drop trigger if exists trg_files_updated_at on public.files;
create trigger trg_files_updated_at
before update on public.files
for each row execute function public.set_updated_at();


-- ---------------------------------------------------------------------
-- 2. ROW LEVEL SECURITY — public.files
-- ---------------------------------------------------------------------
alter table public.files enable row level security;

-- Users can only see their own file rows
create policy "files_select_own"
on public.files for select
to authenticated
using (auth.uid() = user_id);

-- Users can only insert rows for themselves
create policy "files_insert_own"
on public.files for insert
to authenticated
with check (auth.uid() = user_id);

-- Users can only update their own rows
create policy "files_update_own"
on public.files for update
to authenticated
using (auth.uid() = user_id)
with check (auth.uid() = user_id);

-- Users can only delete their own rows
create policy "files_delete_own"
on public.files for delete
to authenticated
using (auth.uid() = user_id);


-- ---------------------------------------------------------------------
-- 3. STORAGE BUCKET
-- ---------------------------------------------------------------------
-- Private bucket — files are only reachable via signed URLs or through
-- the RLS-protected Storage API, never a public URL.
insert into storage.buckets (id, name, public)
values ('user-files', 'user-files', false)
on conflict (id) do nothing;

-- ---------------------------------------------------------------------
-- 4. ROW LEVEL SECURITY — storage.objects (this bucket only)
-- ---------------------------------------------------------------------
-- Convention: every object is stored at "<user_id>/<filename>", so we
-- enforce that the first path segment matches the caller's auth.uid().

create policy "storage_select_own_folder"
on storage.objects for select
to authenticated
using (
  bucket_id = 'user-files'
  and (storage.foldername(name))[1] = auth.uid()::text
);

create policy "storage_insert_own_folder"
on storage.objects for insert
to authenticated
with check (
  bucket_id = 'user-files'
  and (storage.foldername(name))[1] = auth.uid()::text
);

create policy "storage_update_own_folder"
on storage.objects for update
to authenticated
using (
  bucket_id = 'user-files'
  and (storage.foldername(name))[1] = auth.uid()::text
);

create policy "storage_delete_own_folder"
on storage.objects for delete
to authenticated
using (
  bucket_id = 'user-files'
  and (storage.foldername(name))[1] = auth.uid()::text
);


-- ---------------------------------------------------------------------
-- 5. OPTIONAL: plain "notes" table for the generic-table CRUD demo
-- ---------------------------------------------------------------------
create table if not exists public.notes (
    id          uuid primary key default gen_random_uuid(),
    user_id     uuid not null default auth.uid() references auth.users(id) on delete cascade,
    title       text not null,
    body        text,
    created_at  timestamptz not null default now(),
    updated_at  timestamptz not null default now()
);

drop trigger if exists trg_notes_updated_at on public.notes;
create trigger trg_notes_updated_at
before update on public.notes
for each row execute function public.set_updated_at();

alter table public.notes enable row level security;

create policy "notes_select_own"
on public.notes for select
to authenticated
using (auth.uid() = user_id);

create policy "notes_insert_own"
on public.notes for insert
to authenticated
with check (auth.uid() = user_id);

create policy "notes_update_own"
on public.notes for update
to authenticated
using (auth.uid() = user_id)
with check (auth.uid() = user_id);

create policy "notes_delete_own"
on public.notes for delete
to authenticated
using (auth.uid() = user_id);
