// GET /api/job-route?k=<token>
// Used by the morning check & cash pickup email. Lists jobs from the last 10 days with ONLY
// job number, day, route and crew first names. No customer info and no dollar amounts.
// The token itself is never stored here, only its hash.
import { createHash, timingSafeEqual } from "node:crypto";

const TOKEN_HASH = "38d113a462eb671f4c6eeb3c8fd174bd13e60280638f954aef9c44c05ad0f41e";
const DAY = 864e5;
const json = (body, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json", "cache-control": "private, no-store", "x-robots-tag": "noindex, nofollow" },
  });
const isRoute = (e) => /\broute\b/i.test(`${e.first_name || ""} ${e.last_name || ""}`);
const ymd = (d) => new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York" }).format(new Date(d));

async function pull(params) {
  const out = [];
  for (let page = 1; page <= 3; page++) {
    const qs = new URLSearchParams({ ...params, page, page_size: 100 });
    const res = await fetch("https://api.housecallpro.com/jobs?" + qs, {
      headers: { Authorization: "Token " + process.env.HCP_API_KEY, Accept: "application/json" },
    });
    if (!res.ok) throw new Error("HCP " + res.status);
    const d = await res.json();
    out.push(...(d.jobs || []));
    if (page >= (d.total_pages || 1)) break;
  }
  return out;
}

export default async (req) => {
  const got = createHash("sha256").update(new URL(req.url).searchParams.get("k") || "").digest();
  if (!timingSafeEqual(got, Buffer.from(TOKEN_HASH, "hex"))) return json({ error: "not allowed" }, 401);
  if (!process.env.HCP_API_KEY) return json({ error: "HCP_API_KEY is not set" }, 500);
  try {
    const now = Date.now(), seen = new Set();
    const list = await pull({ scheduled_start_min: new Date(now - 10 * DAY).toISOString(), scheduled_start_max: new Date(now + DAY).toISOString() });
    const jobs = list
      .filter((j) => j.invoice_number && !seen.has(j.invoice_number) && seen.add(j.invoice_number))
      .map((j) => {
        const team = j.assigned_employees || [];
        const when = j.work_timestamps?.completed_at || j.schedule?.scheduled_start;
        return {
          job: String(j.invoice_number),
          day: when ? ymd(when) : null,
          route: team.filter(isRoute).map((e) => `${e.first_name || ""} ${e.last_name || ""}`.trim()).join(" + ") || null,
          crew: team.filter((e) => !isRoute(e)).map((e) => String(e.first_name || "").trim()).filter(Boolean),
        };
      })
      .sort((a, b) => String(b.day).localeCompare(String(a.day)));
    return json({ generatedAt: new Date(now).toISOString(), jobs });
  } catch (e) {
    return json({ error: "Housecall Pro lookup failed" }, 502);
  }
};

export const config = { path: "/api/job-route" };
