"""
Streamlit UI for the Supabase File Storage + CRUD app.

Reuses the exact same backend functions as the terminal app
(app/file_crud.py, app/table_crud.py) — this file only adds a
presentation layer, no new business logic. RLS enforcement, the
Edge Function call, and Storage/DB operations are all identical
to the CLI version.

Run with:  streamlit run streamlit_app.py
"""

import os
import tempfile

import streamlit as st

from app import file_crud, table_crud
from app.client import get_client, BUCKET  # noqa: F401 (BUCKET kept for reference)

st.set_page_config(page_title="File Registry", page_icon=None, layout="wide")

# ----------------------------------------------------------------------------
# Design tokens & global styling
# ----------------------------------------------------------------------------
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&display=swap');

    :root {
        --paper: #F7F6F2;
        --paper-2: #FFFFFF;
        --ink: #1B1B18;
        --ink-muted: #6B6A63;
        --hairline: #DEDCD3;
        --accent: #2F5D62;
        --accent-ink: #FFFFFF;
        --success: #3C7A44;
        --success-bg: #E9F2E9;
        --danger: #9B3B34;
        --danger-bg: #F6E9E8;
        --warn-bg: #F4EEDF;
        --warn-ink: #8A6A1F;
    }

    html, body, [class*="css"] { font-family: 'IBM Plex Sans', sans-serif; }
    .stApp { background-color: var(--paper); }

    #MainMenu, footer, header { visibility: hidden; }
    .block-container { padding-top: 2.2rem; max-width: 1080px; }

    h1, h2, h3 { font-family: 'IBM Plex Sans', sans-serif; font-weight: 600; color: var(--ink); letter-spacing: -0.01em; }

    .registry-title { font-size: 1.6rem; font-weight: 600; color: var(--ink); margin-bottom: 0; }
    .registry-sub { font-size: 0.9rem; color: var(--ink-muted); margin-top: 2px; margin-bottom: 1.6rem; }

    .mono { font-family: 'IBM Plex Mono', monospace; font-size: 0.82rem; color: var(--ink); }
    .mono-muted { font-family: 'IBM Plex Mono', monospace; font-size: 0.78rem; color: var(--ink-muted); }

    section[data-testid="stSidebar"] {
        background-color: var(--paper-2);
        border-right: 1px solid var(--hairline);
    }
    section[data-testid="stSidebar"] .block-container { padding-top: 1.6rem; }

    .stTabs [data-baseweb="tab-list"] { gap: 4px; border-bottom: 1px solid var(--hairline); }
    .stTabs [data-baseweb="tab"] {
        height: 38px; background-color: transparent; border-radius: 6px 6px 0 0;
        font-family: 'IBM Plex Sans', sans-serif; font-size: 0.88rem; color: var(--ink-muted);
        padding: 0 16px;
    }
    .stTabs [aria-selected="true"] { color: var(--ink); font-weight: 600; border-bottom: 2px solid var(--accent); }

    div.stButton > button, div.stDownloadButton > button {
        background-color: var(--accent); color: var(--accent-ink); border: none;
        border-radius: 6px; font-family: 'IBM Plex Sans', sans-serif; font-weight: 500;
        font-size: 0.85rem; padding: 0.45rem 1rem;
    }
    div.stButton > button:hover, div.stDownloadButton > button:hover { background-color: #24484C; color: var(--accent-ink); }
    div.stButton > button[kind="secondary"] {
        background-color: transparent; color: var(--ink); border: 1px solid var(--hairline);
    }

    .stTextInput input, .stTextArea textarea {
        background-color: var(--paper-2); border: 1px solid var(--hairline);
        border-radius: 6px; font-family: 'IBM Plex Sans', sans-serif;
    }

    .ledger-row {
        background-color: var(--paper-2); border: 1px solid var(--hairline); border-radius: 8px;
        padding: 14px 18px; margin-bottom: 10px;
    }
    .badge {
        display: inline-block; font-size: 0.72rem; font-weight: 500; padding: 2px 9px;
        border-radius: 4px; font-family: 'IBM Plex Sans', sans-serif;
    }
    .badge-ok { background-color: var(--success-bg); color: var(--success); }
    .badge-pending { background-color: var(--warn-bg); color: var(--warn-ink); }

    .empty-state {
        border: 1px dashed var(--hairline); border-radius: 8px; padding: 2.2rem;
        text-align: center; color: var(--ink-muted); font-size: 0.9rem;
    }

    hr { border-color: var(--hairline); }
    </style>
    """,
    unsafe_allow_html=True,
)

# ----------------------------------------------------------------------------
# Session state / auth
# ----------------------------------------------------------------------------
if "supabase" not in st.session_state:
    st.session_state.supabase = get_client()
if "user" not in st.session_state:
    st.session_state.user = None

supabase = st.session_state.supabase


def render_auth_sidebar():
    with st.sidebar:
        st.markdown('<div class="registry-title">File Registry</div>', unsafe_allow_html=True)
        st.markdown('<div class="registry-sub">Supabase Storage + Postgres, RLS-scoped</div>', unsafe_allow_html=True)

        if st.session_state.user:
            st.markdown(f'<div class="mono-muted">Signed in as</div><div class="mono">{st.session_state.user.email}</div>', unsafe_allow_html=True)
            st.write("")
            if st.button("Sign out", type="secondary", use_container_width=True):
                supabase.auth.sign_out()
                st.session_state.user = None
                st.rerun()
            return

        mode = st.radio("Account", ["Log in", "Sign up"], label_visibility="collapsed", horizontal=True)
        email = st.text_input("Email")
        password = st.text_input("Password", type="password")

        if mode == "Log in":
            if st.button("Log in", use_container_width=True):
                try:
                    res = supabase.auth.sign_in_with_password({"email": email, "password": password})
                    st.session_state.user = res.user
                    st.rerun()
                except Exception as e:  # noqa: BLE001
                    st.error(f"Login failed: {e}")
        else:
            if st.button("Sign up", use_container_width=True):
                try:
                    res = supabase.auth.sign_up({"email": email, "password": password})
                    if res.session is None:
                        st.info("Account created. Check your email to confirm it, then log in.")
                    else:
                        st.session_state.user = res.user
                        st.rerun()
                except Exception as e:  # noqa: BLE001
                    st.error(f"Sign up failed: {e}")


render_auth_sidebar()

if not st.session_state.user:
    st.markdown('<div class="registry-title">File Registry</div>', unsafe_allow_html=True)
    st.markdown('<div class="registry-sub">Sign in from the sidebar to view your files and notes.</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="empty-state">Nothing to show until you\'re authenticated \u2014 '
        "every row here is scoped by Row Level Security to the signed-in user.</div>",
        unsafe_allow_html=True,
    )
    st.stop()

user_id = st.session_state.user.id

# ----------------------------------------------------------------------------
# Header
# ----------------------------------------------------------------------------
st.markdown('<div class="registry-title">File Registry</div>', unsafe_allow_html=True)
st.markdown('<div class="registry-sub">Every row below is filtered by Postgres RLS \u2014 only your data is ever returned.</div>', unsafe_allow_html=True)

tab_files, tab_notes = st.tabs(["Files", "Notes"])

# ----------------------------------------------------------------------------
# FILES TAB
# ----------------------------------------------------------------------------
with tab_files:
    with st.expander("Upload a file", expanded=False):
        uploaded = st.file_uploader("Choose a file", label_visibility="collapsed")
        if uploaded is not None and st.button("Upload", key="upload_btn"):
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = os.path.join(tmp, uploaded.name)
                with open(tmp_path, "wb") as f:
                    f.write(uploaded.getbuffer())
                try:
                    with st.spinner("Uploading and running server-side validation..."):
                        row = file_crud.upload_file(supabase, user_id, tmp_path)
                    st.success(f"Uploaded \u201c{row['filename']}\u201d")
                    st.rerun()
                except Exception as e:  # noqa: BLE001
                    st.error(f"Upload failed: {e}")

    st.write("")
    files = file_crud.list_files(supabase, user_id)

    if not files:
        st.markdown('<div class="empty-state">No files yet \u2014 upload one above to get started.</div>', unsafe_allow_html=True)

    for row in files:
        with st.container():
            st.markdown('<div class="ledger-row">', unsafe_allow_html=True)
            c1, c2, c3 = st.columns([3, 2, 2])

            with c1:
                st.markdown(f"**{row['filename']}**")
                st.markdown(f'<span class="mono-muted">{row["id"]}</span>', unsafe_allow_html=True)

            with c2:
                badge_cls = "badge-ok" if row["is_validated"] else "badge-pending"
                badge_txt = "validated" if row["is_validated"] else "pending validation"
                st.markdown(f'<span class="badge {badge_cls}">{badge_txt}</span>', unsafe_allow_html=True)
                st.markdown(
                    f'<div class="mono-muted" style="margin-top:6px">{row["size_bytes"] or 0} bytes &middot; {row["content_type"] or "unknown"}</div>',
                    unsafe_allow_html=True,
                )

            with c3:
                b1, b2 = st.columns(2)
                with b1:
                    try:
                        data = supabase.storage.from_(file_crud.BUCKET).download(row["storage_path"])
                        st.download_button("Download", data=data, file_name=row["filename"], key=f"dl_{row['id']}", use_container_width=True)
                    except Exception:  # noqa: BLE001
                        st.button("Download", disabled=True, key=f"dl_disabled_{row['id']}", use_container_width=True)
                with b2:
                    if st.button("Delete", key=f"del_{row['id']}", type="secondary", use_container_width=True):
                        file_crud.delete_file(supabase, row["id"])
                        st.rerun()

            with st.expander("Rename or replace"):
                rc1, rc2 = st.columns(2)
                with rc1:
                    new_name = st.text_input("New filename", key=f"rename_{row['id']}")
                    if st.button("Rename", key=f"rename_btn_{row['id']}"):
                        if new_name:
                            file_crud.update_metadata(supabase, row["id"], filename=new_name)
                            st.rerun()
                with rc2:
                    replacement = st.file_uploader("Replacement file", key=f"replace_{row['id']}")
                    if replacement is not None and st.button("Replace content", key=f"replace_btn_{row['id']}"):
                        with tempfile.TemporaryDirectory() as tmp:
                            tmp_path = os.path.join(tmp, replacement.name)
                            with open(tmp_path, "wb") as f:
                                f.write(replacement.getbuffer())
                            file_crud.replace_file(supabase, user_id, row["id"], tmp_path)
                            st.rerun()

            st.markdown("</div>", unsafe_allow_html=True)

# ----------------------------------------------------------------------------
# NOTES TAB
# ----------------------------------------------------------------------------
with tab_notes:
    with st.expander("New note", expanded=False):
        title = st.text_input("Title", key="note_title")
        body = st.text_area("Body", key="note_body")
        if st.button("Create note"):
            if title:
                table_crud.create_note(supabase, user_id, title, body)
                st.rerun()
            else:
                st.error("Title is required.")

    st.write("")
    notes = table_crud.list_notes(supabase, user_id)

    if not notes:
        st.markdown('<div class="empty-state">No notes yet \u2014 create one above.</div>', unsafe_allow_html=True)

    for note in notes:
        with st.container():
            st.markdown('<div class="ledger-row">', unsafe_allow_html=True)
            c1, c2 = st.columns([4, 1])
            with c1:
                st.markdown(f"**{note['title']}**")
                if note.get("body"):
                    st.markdown(note["body"])
                st.markdown(f'<span class="mono-muted">{note["id"]}</span>', unsafe_allow_html=True)
            with c2:
                if st.button("Delete", key=f"del_note_{note['id']}", type="secondary", use_container_width=True):
                    table_crud.delete_note(supabase, note["id"])
                    st.rerun()
            st.markdown("</div>", unsafe_allow_html=True)
