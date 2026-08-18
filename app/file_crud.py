"""
CRUD operations for files: Storage object + matching row in
public.files. Every object is stored under "<user_id>/<filename>" so
the storage.objects RLS policies (which check the first path segment
against auth.uid()) apply correctly.
"""

import mimetypes
import os
from datetime import datetime

from supabase import Client

from .client import BUCKET


def _storage_path(user_id: str, filename: str) -> str:
    return f"{user_id}/{filename}"


# ---------------------------------------------------------------- CREATE ----
def upload_file(supabase: Client, user_id: str, local_path: str) -> dict:
    if not os.path.isfile(local_path):
        raise FileNotFoundError(local_path)

    filename = os.path.basename(local_path)
    storage_path = _storage_path(user_id, filename)
    content_type = mimetypes.guess_type(local_path)[0] or "application/octet-stream"
    size_bytes = os.path.getsize(local_path)

    with open(local_path, "rb") as f:
        supabase.storage.from_(BUCKET).upload(
            path=storage_path,
            file=f,
            file_options={"content-type": content_type, "upsert": "false"},
        )

    row = (
        supabase.table("files")
        .insert(
            {
                "user_id": user_id,
                "filename": filename,
                "storage_path": storage_path,
                "content_type": content_type,
                "size_bytes": size_bytes,
            }
        )
        .execute()
    )
    file_row = row.data[0]

    # --- Call the Edge Function to run server-side validation ---------------
    try:
        fn_res = supabase.functions.invoke(
            "validate-file", invoke_options={"body": {"file_id": file_row["id"]}}
        )
        print(f"Edge Function result: {fn_res}")
    except Exception as e:  # noqa: BLE001
        print(f"(Edge Function call failed — file still uploaded. Detail: {e})")

    return file_row


# ------------------------------------------------------------------ READ ----
def list_files(supabase: Client, user_id: str) -> list[dict]:
    res = (
        supabase.table("files")
        .select("*")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .execute()
    )
    return res.data


def get_file_metadata(supabase: Client, file_id: str) -> dict | None:
    res = supabase.table("files").select("*").eq("id", file_id).execute()
    return res.data[0] if res.data else None


def download_file(supabase: Client, file_id: str, save_dir: str = ".") -> str:
    meta = get_file_metadata(supabase, file_id)
    if not meta:
        raise ValueError("No metadata row found for that id (or RLS hid it).")

    data = supabase.storage.from_(BUCKET).download(meta["storage_path"])
    dest_path = os.path.join(save_dir, meta["filename"])
    with open(dest_path, "wb") as f:
        f.write(data)
    return dest_path


# ---------------------------------------------------------------- UPDATE ----
def update_metadata(supabase: Client, file_id: str, **fields) -> dict:
    res = supabase.table("files").update(fields).eq("id", file_id).execute()
    if not res.data:
        raise ValueError("Update matched no rows (wrong id, or RLS blocked it).")
    return res.data[0]


def replace_file(supabase: Client, user_id: str, file_id: str, new_local_path: str) -> dict:
    meta = get_file_metadata(supabase, file_id)
    if not meta:
        raise ValueError("No metadata row found for that id.")

    content_type = mimetypes.guess_type(new_local_path)[0] or "application/octet-stream"
    size_bytes = os.path.getsize(new_local_path)

    with open(new_local_path, "rb") as f:
        supabase.storage.from_(BUCKET).upload(
            path=meta["storage_path"],
            file=f,
            file_options={"content-type": content_type, "upsert": "true"},
        )

    return update_metadata(
        supabase,
        file_id,
        content_type=content_type,
        size_bytes=size_bytes,
        is_validated=False,  # needs re-validation after replacement
    )


# ---------------------------------------------------------------- DELETE ----
def delete_file(supabase: Client, file_id: str) -> None:
    meta = get_file_metadata(supabase, file_id)
    if not meta:
        raise ValueError("No metadata row found for that id.")

    supabase.storage.from_(BUCKET).remove([meta["storage_path"]])
    supabase.table("files").delete().eq("id", file_id).execute()
