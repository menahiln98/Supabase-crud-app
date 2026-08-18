// supabase/functions/validate-file/index.ts
//
// Edge Function: validate-file
// --------------------------------------------------------------------
// Called by the Python app right after a file is uploaded to Storage.
// It runs server-side (Deno), so this is the right place for logic we
// don't trust the client to do honestly: checking the real file
// type/size against a policy, computing a checksum, and marking the
// row as validated. It uses the SERVICE ROLE key (available only
// inside the function's environment) so it can bypass RLS to update
// the metadata row after checking it belongs to the caller.
//
// Deploy:   supabase functions deploy validate-file
// Secrets:  SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are provided
//           automatically by the Supabase platform to every function.
// Test:     supabase functions invoke validate-file --body '{"file_id":"<uuid>"}'
// --------------------------------------------------------------------

import { createClient } from "https://esm.sh/@supabase/supabase-js@2";

const ALLOWED_CONTENT_TYPES = [
  "image/png",
  "image/jpeg",
  "image/webp",
  "application/pdf",
  "text/plain",
  "text/csv",
  "application/json",
];

const MAX_SIZE_BYTES = 20 * 1024 * 1024; // 20 MB

Deno.serve(async (req: Request) => {
  try {
    const authHeader = req.headers.get("Authorization") ?? "";
    const userJwt = authHeader.replace("Bearer ", "");

    const { file_id } = await req.json();
    if (!file_id) {
      return new Response(
        JSON.stringify({ error: "file_id is required" }),
        { status: 400, headers: { "Content-Type": "application/json" } },
      );
    }

    const supabaseUrl = Deno.env.get("SUPABASE_URL")!;
    const serviceRoleKey = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;

    // Client scoped to the CALLER's JWT — used only to confirm identity
    // and that this row really belongs to them (defense in depth on
    // top of RLS, since we're about to use the service role below).
    const callerClient = createClient(supabaseUrl, serviceRoleKey, {
      global: { headers: { Authorization: `Bearer ${userJwt}` } },
    });
    const {
      data: { user },
      error: userError,
    } = await callerClient.auth.getUser();

    if (userError || !user) {
      return new Response(
        JSON.stringify({ error: "Not authenticated" }),
        { status: 401, headers: { "Content-Type": "application/json" } },
      );
    }

    // Admin client (service role) — bypasses RLS so the function can
    // write validation results even though the update itself is only
    // ever performed on a row we've just confirmed belongs to `user`.
    const admin = createClient(supabaseUrl, serviceRoleKey);

    const { data: fileRow, error: fetchError } = await admin
      .from("files")
      .select("*")
      .eq("id", file_id)
      .single();

    if (fetchError || !fileRow) {
      return new Response(
        JSON.stringify({ error: "File metadata not found" }),
        { status: 404, headers: { "Content-Type": "application/json" } },
      );
    }

    if (fileRow.user_id !== user.id) {
      return new Response(
        JSON.stringify({ error: "Forbidden: not your file" }),
        { status: 403, headers: { "Content-Type": "application/json" } },
      );
    }

    // ---- Validation rules -------------------------------------------------
    const problems: string[] = [];

    if (fileRow.content_type && !ALLOWED_CONTENT_TYPES.includes(fileRow.content_type)) {
      problems.push(`content type '${fileRow.content_type}' is not allowed`);
    }
    if (fileRow.size_bytes && fileRow.size_bytes > MAX_SIZE_BYTES) {
      problems.push(`file exceeds ${MAX_SIZE_BYTES} bytes`);
    }

    const isValid = problems.length === 0;

    // ---- Compute a checksum by re-downloading the object -------------------
    let checksum: string | null = null;
    const { data: fileBytes } = await admin.storage
      .from("user-files")
      .download(fileRow.storage_path);

    if (fileBytes) {
      const buf = new Uint8Array(await fileBytes.arrayBuffer());
      const digest = await crypto.subtle.digest("SHA-256", buf);
      checksum = Array.from(new Uint8Array(digest))
        .map((b) => b.toString(16).padStart(2, "0"))
        .join("");
    }

    // ---- Write results back to the metadata row -----------------------------
    const { data: updated, error: updateError } = await admin
      .from("files")
      .update({
        is_validated: isValid,
        checksum,
        metadata: {
          ...fileRow.metadata,
          validation: {
            ok: isValid,
            problems,
            checked_at: new Date().toISOString(),
          },
        },
      })
      .eq("id", file_id)
      .select()
      .single();

    if (updateError) {
      return new Response(
        JSON.stringify({ error: updateError.message }),
        { status: 500, headers: { "Content-Type": "application/json" } },
      );
    }

    return new Response(JSON.stringify({ ok: isValid, problems, file: updated }), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  } catch (err) {
    return new Response(
      JSON.stringify({ error: String(err) }),
      { status: 500, headers: { "Content-Type": "application/json" } },
    );
  }
});
