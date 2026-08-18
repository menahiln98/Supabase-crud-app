"""
Terminal CRUD app for Supabase Storage + Postgres.

Run with:  python -m app.main
(from the project root, so the `app` package resolves)
"""

from . import file_crud, table_crud
from .client import get_client, login_or_signup

MENU = """
==================== Supabase CRUD App ====================
 Files:
   1. Upload a file            (Create)
   2. List my files            (Read)
   3. Download a file          (Read)
   4. Update file metadata     (Update)
   5. Replace a file's content (Update)
   6. Delete a file            (Delete)

 Notes (plain table demo):
   7. Create a note
   8. List my notes
   9. Update a note
  10. Delete a note

   0. Exit
=============================================================
"""


def run():
    supabase = get_client()
    user = login_or_signup(supabase)
    user_id = user.id

    while True:
        print(MENU)
        choice = input("Choose an option: ").strip()

        try:
            if choice == "1":
                path = input("Local file path to upload: ").strip()
                row = file_crud.upload_file(supabase, user_id, path)
                print("Uploaded:", row)

            elif choice == "2":
                rows = file_crud.list_files(supabase, user_id)
                if not rows:
                    print("No files yet.")
                for r in rows:
                    print(
                        f"- {r['id']} | {r['filename']} | "
                        f"{r['size_bytes']} bytes | validated={r['is_validated']}"
                    )

            elif choice == "3":
                file_id = input("File id to download: ").strip()
                save_dir = input("Save to directory [.]: ").strip() or "."
                dest = file_crud.download_file(supabase, file_id, save_dir)
                print("Saved to:", dest)

            elif choice == "4":
                file_id = input("File id to update: ").strip()
                new_name = input("New filename (blank to skip): ").strip()
                fields = {}
                if new_name:
                    fields["filename"] = new_name
                row = file_crud.update_metadata(supabase, file_id, **fields)
                print("Updated:", row)

            elif choice == "5":
                file_id = input("File id whose content to replace: ").strip()
                new_path = input("New local file path: ").strip()
                row = file_crud.replace_file(supabase, user_id, file_id, new_path)
                print("Replaced. New metadata:", row)

            elif choice == "6":
                file_id = input("File id to delete: ").strip()
                file_crud.delete_file(supabase, file_id)
                print("Deleted.")

            elif choice == "7":
                title = input("Note title: ").strip()
                body = input("Note body: ").strip()
                row = table_crud.create_note(supabase, user_id, title, body)
                print("Created:", row)

            elif choice == "8":
                rows = table_crud.list_notes(supabase, user_id)
                if not rows:
                    print("No notes yet.")
                for r in rows:
                    print(f"- {r['id']} | {r['title']}")

            elif choice == "9":
                note_id = input("Note id to update: ").strip()
                title = input("New title (blank to skip): ").strip()
                fields = {}
                if title:
                    fields["title"] = title
                row = table_crud.update_note(supabase, note_id, **fields)
                print("Updated:", row)

            elif choice == "10":
                note_id = input("Note id to delete: ").strip()
                table_crud.delete_note(supabase, note_id)
                print("Deleted.")

            elif choice == "0":
                print("Bye!")
                break

            else:
                print("Not a valid option.")

        except Exception as e:  # noqa: BLE001
            print("Error:", e)


if __name__ == "__main__":
    run()
