// Cleanout-services-nj landing page quote form -> Zapier ("CLEANOUT QUOTE REQUEST" zap).
// The Zapier catch-hook URL is kept OUT of the public repo: set it in Netlify as
// the env var ZAPIER_HOOK_CLEANOUT. The zap maps the forwarded fields.
export default async (req) => {
  if (req.method !== "POST") return new Response("Method not allowed", { status: 405 });

  const hook = process.env.ZAPIER_HOOK_CLEANOUT;
  if (!hook) return new Response("Not configured", { status: 500 });

  const raw = await req.text();
  let data = {};
  try { data = JSON.parse(raw); }
  catch { try { data = Object.fromEntries(new URLSearchParams(raw)); } catch { data = {}; } }

  // Honeypot: bots fill the hidden "company" field; humans never see it.
  if (data && typeof data.company === "string" && data.company.trim() !== "") {
    return new Response("ok", { status: 200 }); // accept silently, don't forward
  }
  if (data && "company" in data) delete data.company;

  const payload = {
    ...data,
    source: data.source || "cleanout-services-nj",
    submitted_at: new Date().toISOString(),
  };

  try {
    await fetch(hook, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  } catch (e) {
    // swallow — lead capture must never block the user
  }
  return new Response("ok", { status: 200 });
};
