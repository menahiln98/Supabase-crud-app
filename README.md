# Supabase File Storage + CRUD App (Python)

A terminal CRUD app that stores files in Supabase Storage and their metadata
in Postgres, with Row Level Security so each user only ever sees their own
data, plus an Edge Function that validates every file server-side right
after upload.

## What's in here

```
supabase-crud-app/
├── app/
│   ├── client.py       # Supabase client + email/password auth
│   ├── file_crud.py    # Create/Read/Update/Delete for files (Storage + table)
│   ├── table_crud.py   # Same CRUD pattern for a plain table (notes)
│   └── main.py          # Terminal menu — entry point
├── sql/
│   └── schema.sql       # files + notes tables, RLS policies, storage bucket
├── edge-functions/
│   └── validate-file/
│       └── index.ts     # Edge Function: runs on every upload
├── requirements.txt
└── .env.example
```

## 1. Create the Supabase project

You're already doing this in the dashboard (app.supabase.com → New project).
Once it finishes provisioning:

- Go to **Project Settings → API** and copy:
  - **Project URL**
  - **anon public** key (do *not* use the service_role key in the Python app —
    that key bypasses RLS entirely; it's only used inside the Edge Function).

## 2. Set up the database, storage bucket, and RLS

Open **SQL Editor → New query** in the dashboard, paste in the contents of
`sql/schema.sql`, and run it. This creates:

- `public.files` — metadata table (filename, storage_path, content_type,
  size_bytes, checksum, is_validated, timestamps).
- `public.notes` — a plain table for the "generic table CRUD" requirement.
- The `user-files` Storage bucket (private).
- RLS policies on both tables and on `storage.objects`, all scoped to
  `auth.uid() = user_id` (or, for storage, to the first folder segment of
  the object path matching the caller's user id).

Because RLS is enabled, **no request works until the caller is logged in**
as a Supabase Auth user — this is what makes the security enforcement real
rather than just client-side convention.

## 3. Configure the Python app

```bash
cd supabase-crud-app
python -m venv venv && source venv/bin/activate   # optional but recommended
pip install -r requirements.txt
cp .env.example .env
# edit .env and paste in SUPABASE_URL and SUPABASE_ANON_KEY
```

## 4. Deploy the Edge Function

Install the Supabase CLI (once): https://supabase.com/docs/guides/cli

```bash
npm install -g supabase
supabase login
supabase link --project-ref YOUR-PROJECT-REF   # find ref in the project URL
supabase functions deploy validate-file
```

The function needs no manual secrets — `SUPABASE_URL` and
`SUPABASE_SERVICE_ROLE_KEY` are injected automatically into every Edge
Function's environment by the platform.

### Test the function directly (before wiring it into the app)

```bash
# Grab a user JWT: log in through the Python app once, or via
# supabase.auth.sign_in_with_password in a Python REPL, and print
# session.access_token.

supabase functions invoke validate-file \
  --body '{"file_id":"<a real files.id from the table>"}'
```

You can also watch logs live while testing:

```bash
supabase functions logs validate-file --follow
```

The Python app calls this function automatically as the last step of
`upload_file()` (see `app/file_crud.py`), so once deployed you don't need to
call it manually — every upload in the terminal app triggers it.

## 5. Run the app

### Terminal version

```bash
python -m app.main
```

### Web UI (Streamlit)

```bash
streamlit run streamlit_app.py
```

This opens a browser tab with a sign-in sidebar, a Files tab (upload, download,
rename, replace, delete, with a validated/pending badge per file), and a Notes
tab (create, list, delete). It calls the exact same `app/file_crud.py` and
`app/table_crud.py` functions as the terminal app — same Storage calls, same
metadata table, same Edge Function invocation on upload, same RLS enforcement.
No separate backend or API layer is needed since `supabase-py` talks to
Supabase directly from the Streamlit process.

You'll be asked to sign up (first run) or log in. After that you get a
numbered menu covering all CRUD operations for files and for notes.

### Try the RLS boundary

Sign up two different accounts (two emails) and upload files under each.
Notice that each account's "List my files" only ever shows its own rows —
even though both accounts share the same table and bucket. That's RLS
doing its job, not application-level filtering (the `.eq("user_id", ...)`
filter in the Python code is a nicety; try removing it and you'll see the
result is identical, because Postgres itself refuses to return the other
user's rows).

## How the CRUD maps to Supabase operations

| Operation | Files | Notes (plain table) |
|---|---|---|
| Create | `storage.upload()` + `table("files").insert()` + Edge Function call | `table("notes").insert()` |
| Read | `table("files").select()` + `storage.download()` | `table("notes").select()` |
| Update | `table("files").update()` and/or `storage.upload(upsert=true)` | `table("notes").update()` |
| Delete | `storage.remove()` + `table("files").delete()` | `table("notes").delete()` |

## Notes on the Edge Function's role

The Edge Function (`validate-file`) exists so that file-type/size checks and
checksum generation happen **server-side**, where a malicious or buggy
client can't skip or fake them. It:

1. Verifies the caller's JWT and confirms the file row belongs to them.
2. Re-downloads the file from Storage (using the service role key, inside
   the trusted server environment) and checks its declared content type and
   size against an allow-list.
3. Computes a SHA-256 checksum.
4. Writes `is_validated`, `checksum`, and a `metadata.validation` object
   back onto the row.

This is the pattern the task describes: "logic that shouldn't happen on the
client" — the client only ever sees the *result* (`is_validated: true/false`),
never controls the validation itself.