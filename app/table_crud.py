"""
Plain CRUD against a normal Postgres table (public.notes) — no Storage
involved. Demonstrates the same RLS pattern (auth.uid() = user_id)
applied to ordinary rows, per the task's last bullet ("Build the
similar CRUD application for Supabase tables too").
"""

from supabase import Client


def create_note(supabase: Client, user_id: str, title: str, body: str = "") -> dict:
    res = (
        supabase.table("notes")
        .insert({"user_id": user_id, "title": title, "body": body})
        .execute()
    )
    return res.data[0]


def list_notes(supabase: Client, user_id: str) -> list[dict]:
    res = (
        supabase.table("notes")
        .select("*")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .execute()
    )
    return res.data


def get_note(supabase: Client, note_id: str) -> dict | None:
    res = supabase.table("notes").select("*").eq("id", note_id).execute()
    return res.data[0] if res.data else None


def update_note(supabase: Client, note_id: str, **fields) -> dict:
    res = supabase.table("notes").update(fields).eq("id", note_id).execute()
    if not res.data:
        raise ValueError("Update matched no rows (wrong id, or RLS blocked it).")
    return res.data[0]


def delete_note(supabase: Client, note_id: str) -> None:
    supabase.table("notes").delete().eq("id", note_id).execute()
