// Jersey Junkers® — "Request a guide" (public)
// POST /api/guide-request  JSON {topic, details?, notify?, email?, page?, website(honeypot)}
//   or a plain form post (no-JS fallback), which redirects back to the page.
// Stores the request in Netlify Blobs store "guide-requests" (key req/<id>).
// The email is kept only when the visitor ticks "Email me when this guide is published",
// and only for that one message (see guide-requests-admin.mjs, which sends it and then deletes it).
// Optional office alert: ZAPIER_HOOK_GUIDE_REQUEST (topic/details only, never the email).
import { createHash, randomUUID } from "node:crypto";
import { getStore } from "@netlify/blobs";

const json = (body, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json", "cache-control": "no-store", "x-robots-tag": "noindex" } });
const clean = (s, max) => String(s ?? "").replace(/\r/g, "").replace(/<[^>]*>/g, "").trim().slice(0, max);
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
const PER_HOUR = 5;

export default async (req) => {
  if (req.method !== "POST") return json({ error: "method not allowed" }, 405);
  const ctype = req.headers.get("content-type") || "";
  const isForm = !ctype.includes("application/json");
  let data = {};
  try {
    if (isForm) data = Object.fromEntries((await req.formData()).entries());
    else data = await req.json();
  } catch { return json({ error: "bad request" }, 400); }

  const page = clean(data.page, 120).replace(/[^a-z0-9/-]/g, "") || "hub";
  const back = (q) => new Response(null, { status: 303, headers: { location: `/guides/${page === "hub" ? "" : page + "/"}?request=${q}#request-guide` } });
  const done = (status, body, q) => (isForm ? back(q) : json(body, status));

  // Honeypot: pretend success so bots learn nothing.
  if (clean(data.website, 200)) return done(200, { ok: true }, "sent");

  const topic = clean(data.topic, 200);
  const details = clean(data.details, 1000);
  const notify = data.notify === true || data.notify === "on" || data.notify === "true";
  const email = notify ? clean(data.email, 200).toLowerCase() : "";
  if (topic.length < 3) return done(400, { error: "Please describe the topic." }, "error");
  if (notify && !EMAIL.test(email)) return done(400, { error: "Please enter a valid email." }, "error");

  const store = getStore("guide-requests");

  // Light rate limit per IP (hashed; the IP itself is never stored).
  const ip = req.headers.get("x-nf-client-connection-ip") || req.headers.get("x-forwarded-for") || "";
  const hour = new Date().toISOString().slice(0, 13);
  const rlKey = `rl/${hour}/${createHash("sha256").update("jj-gr:" + ip).digest("hex").slice(0, 32)}`;
  const n = ((await store.get(rlKey, { type: "json" })) || 0) + 1;
  if (n > PER_HOUR) return done(429, { error: "Too many requests. Please try again later." }, "error");
  await store.setJSON(rlKey, n);

  const id = `${Date.now().toString(36)}-${randomUUID().slice(0, 8)}`;
  const record = { id, topic, details, page, created: new Date().toISOString(), status: "new" };
  if (email) record.email = email;
  await store.setJSON(`req/${id}`, record);

  const hook = process.env.ZAPIER_HOOK_GUIDE_REQUEST;
  if (hook) {
    try {
      await fetch(hook, { method: "POST", headers: { "content-type": "application/json" },
        body: JSON.stringify({ id, topic, details, page, wants_email: !!email, created: record.created }) });
    } catch { /* the request is already saved; the alert is best effort */ }
  }
  return done(200, { ok: true }, "sent");
};

export const config = { path: "/api/guide-request" };
