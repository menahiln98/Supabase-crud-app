"""
Creates the Supabase client and handles email/password auth.

IMPORTANT: we always use the ANON key here, never the service role key.
RLS policies only take effect (i.e. only actually protect anything) when
requests carry a logged-in user's JWT through the anon key client. The
service role key bypasses RLS entirely and must only ever be used
server-side (that's exactly what the Edge Function does).
"""

import os
import sys
from getpass import getpass

from dotenv import load_dotenv
from supabase import create_client, Client

load_dotenv()

SUPABASE_URL = os.environ.get("SUPABASE_URL")
SUPABASE_ANON_KEY = os.environ.get("SUPABASE_ANON_KEY")
BUCKET = os.environ.get("SUPABASE_BUCKET", "user-files")


def get_client() -> Client:
    if not SUPABASE_URL or not SUPABASE_ANON_KEY:
        sys.exit(
            "Missing SUPABASE_URL / SUPABASE_ANON_KEY.\n"
            "Copy .env.example to .env and fill in your project's values."
        )
    return create_client(SUPABASE_URL, SUPABASE_ANON_KEY)


def login_or_signup(supabase: Client):
    """
    Simple terminal auth flow. RLS policies are keyed on auth.uid(), so
    the app needs an authenticated session before any CRUD call will
    return/accept rows.
    """
    print("\n--- Supabase Auth ---")
    print("1. Log in")
    print("2. Sign up (new account)")
    choice = input("Choose [1/2]: ").strip()

    email = input("Email: ").strip()
    password = getpass("Password: ")

    if choice == "2":
        res = supabase.auth.sign_up({"email": email, "password": password})
        if res.user is None:
            sys.exit("Sign up failed.")
        # If your project has "Confirm email" enabled, there will be no
        # session yet — the user must confirm via email, then log in.
        if res.session is None:
            print(
                "Account created. Check your email to confirm it, "
                "then run this program again and log in."
            )
            sys.exit(0)
        print(f"Signed up and logged in as {email}")
        return res.user
    else:
        res = supabase.auth.sign_in_with_password(
            {"email": email, "password": password}
        )
        if res.user is None:
            sys.exit("Login failed. Check your credentials.")
        print(f"Logged in as {email}")
        return res.user
