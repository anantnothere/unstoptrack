"use client";
/**
 * Step-by-step setup guide for connecting Unstop to TrustTrack, written for someone
 * without much technical experience. Every code block is generated from this
 * deployment's real addresses, so it can be copied as-is.
 */
import { useState } from "react";
import Link from "next/link";
import { AlertTriangle, CheckCircle2, Circle, Info, Printer } from "lucide-react";
import { useApi } from "@/lib/api";
import { cn, timeAgo } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { StatusBadge } from "@/components/ui/badge";
import { CodeBlock } from "@/components/ui/misc";
import { Table, TD, TH, THead, TR } from "@/components/ui/table";

const WHEN: Record<string, string> = {
  signup_completed: "A new Unstop account has just been created successfully",
  event_registration_completed: "A student's registration for an event is confirmed",
  competition_registration_completed: "A student's registration for a competition or quiz is confirmed",
  application_submitted: "A student's application (internship, job, programme) is submitted successfully",
  payment_completed: "A payment has been verified with the payment gateway",
};
const DEDUPE: Record<string, string> = {
  signup_completed: "the new user's ID",
  event_registration_completed: "the event registration ID",
  competition_registration_completed: "the competition / quiz registration ID",
  application_submitted: "the application ID",
  payment_completed: "the order or payment ID",
};

/* ------------------------------------------------------------------ building blocks */
function Step({ n, title, who, time, done, children }: {
  n: number; title: string; who: string; time: string; done?: boolean | null; children: React.ReactNode;
}) {
  return (
    <section id={`step-${n}`} className="relative scroll-mt-6 break-inside-avoid-page pl-14">
      <span aria-hidden className={cn("absolute left-0 top-0 grid size-10 place-items-center rounded-full text-[16px] font-extrabold",
        done ? "bg-success text-white" : "bg-navy text-white")}>{done ? <CheckCircle2 className="size-5" /> : n}</span>
      <span aria-hidden className="absolute bottom-0 left-[19px] top-12 w-[2px] bg-line print:hidden" />
      <h2 className="pt-1.5 text-[20px] font-extrabold tracking-tight text-navy">Step {n}: {title}</h2>
      <p className="mt-1 text-[13px] text-ink-muted">
        <b className="font-semibold text-ink">Who:</b> {who} &nbsp;&nbsp; <b className="font-semibold text-ink">Time:</b> {time}
        {done !== undefined && done !== null && <> &nbsp;&nbsp; {done ? <StatusBadge status="verified" label="Done" /> : <StatusBadge status="not_verified" label="Not done yet" />}</>}
      </p>
      <div className="mt-4 space-y-4 pb-12 text-[14px] leading-relaxed text-ink [&_p]:max-w-[78ch]">{children}</div>
    </section>
  );
}

function Callout({ tone = "info", title, children }: { tone?: "info" | "warn" | "good"; title: string; children: React.ReactNode }) {
  const s = { info: "border-navy/20 bg-navy-soft", warn: "border-warning/30 bg-warning-soft", good: "border-success/25 bg-success-soft" }[tone];
  const Icon = tone === "warn" ? AlertTriangle : tone === "good" ? CheckCircle2 : Info;
  return (
    <div className={cn("flex gap-3 rounded-xl border px-4 py-3", s)}>
      <Icon className={cn("mt-0.5 size-4 shrink-0", tone === "warn" ? "text-warning" : tone === "good" ? "text-success" : "text-navy")} />
      <div className="text-[13px] leading-relaxed"><b className="font-semibold">{title}</b><div className="mt-0.5">{children}</div></div>
    </div>
  );
}

/** Numbered instructions: only used where order matters. */
function Do({ items }: { items: React.ReactNode[] }) {
  return (
    <ol className="space-y-2">
      {items.map((it, i) => (
        <li key={i} className="flex gap-3">
          <span className="mt-0.5 grid size-6 shrink-0 place-items-center rounded-full bg-brand text-[12px] font-bold text-ink">{i + 1}</span>
          <div className="min-w-0 flex-1">{it}</div>
        </li>
      ))}
    </ol>
  );
}

function LineByLine({ rows }: { rows: [string, string][] }) {
  return (
    <div className="overflow-hidden rounded-xl border border-line">
      <div className="border-b border-line bg-canvas px-4 py-2 text-[13px] font-semibold">What each part does</div>
      <dl className="divide-y divide-line">
        {rows.map(([code, what]) => (
          <div key={code} className="grid gap-1 px-4 py-2.5 md:grid-cols-[minmax(0,2fr)_3fr] md:gap-4">
            <dt><code className="break-all rounded bg-canvas px-1.5 py-0.5 text-[12px]">{code}</code></dt>
            <dd className="text-[13px] text-ink-muted">{what}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

function Choice<T extends string>({ value, onChange, options }: { value: T; onChange: (v: T) => void; options: { value: T; label: string; hint: string }[] }) {
  return (
    <div role="tablist" className="grid gap-2 sm:grid-cols-2 print:hidden">
      {options.map((o) => (
        <button key={o.value} role="tab" aria-selected={value === o.value} type="button" onClick={() => onChange(o.value)}
          className={cn("rounded-xl border p-3 text-left transition-colors", value === o.value ? "border-navy bg-navy-soft" : "border-line bg-surface hover:bg-canvas")}>
          <div className="flex items-center gap-2 text-[14px] font-semibold text-navy">
            {value === o.value ? <CheckCircle2 className="size-4" /> : <Circle className="size-4 text-ink-faint" />}{o.label}
          </div>
          <p className="mt-0.5 text-[12px] text-ink-muted">{o.hint}</p>
        </button>
      ))}
    </div>
  );
}

const K = ({ children }: { children: React.ReactNode }) => <code className="rounded bg-canvas px-1.5 py-0.5 text-[12.5px]">{children}</code>;
const UI = ({ children }: { children: React.ReactNode }) => <b className="font-semibold">{children}</b>;

/* ------------------------------------------------------------------ the guide */
export function TrackingGuide({ data }: { data: any }) {
  const campaigns = useApi<any>("/api/admin/campaigns");
  const keys = useApi<any>("/api/admin/postback-keys");
  const [installVia, setInstallVia] = useState<"gtm" | "code">("gtm");
  const [eventsVia, setEventsVia] = useState<"browser" | "server">("browser");
  const [browserVia, setBrowserVia] = useState<"gtm" | "code">("gtm");

  const base: string = String(data.tracker_url).replace(/\/v1\/trusttrack\.js$/, "");
  const postbackUrl: string = data.postback_endpoint;
  const events: any[] = data.events || [];
  const pixelSeen = (data.by_source?.pixel?.total || 0) > 0;
  const postbackSeen = (data.by_source?.postback?.total || 0) > 0;
  const activeKeys = (keys.data?.items || []).filter((k: any) => k.active).length;
  const verifiedCount = events.filter((e) => e.install_status === "verified").length;

  // which events do live campaigns actually pay for?
  const paidBy: Record<string, string[]> = {};
  (campaigns.data?.items || []).filter((c: any) => c.status === "active").forEach((c: any) =>
    (c.rules || []).filter((r: any) => r.is_active).forEach((r: any) => { (paidBy[r.event_type] ||= []).push(c.name); }));
  const neededEvents = events.filter((e) => paidBy[e.key]?.length);
  const prefer = ["competition_registration_completed", "event_registration_completed", "application_submitted", "signup_completed", "payment_completed"];
  const exampleEvent = prefer.find((k) => paidBy[k]?.length) || "competition_registration_completed";

  const globalSnippet: string = data.global_snippet;
  const trackerEndpoint = (globalSnippet.match(/endpoint:\s*"([^"]+)"/) || [])[1] || base;

  const codeExample = `// Example: Unstop's existing code that registers a student.
// Only the lines marked "NEW" are added. Everything else already exists.
async function register(opportunityId) {
  const result = await api.post("/register/" + opportunityId);      // existing: saves the registration

  // NEW: tell TrustTrack the registration really succeeded
  TrustTrack.track("${exampleEvent}", {
    dedupe_key: String(result.registrationId)                        // NEW: Unstop's own ID for this registration
  });

  showSuccessMessage("You're registered!");                          // existing
}`;

  const dataLayerPush = `// Add this where Unstop's code already knows the action SUCCEEDED
// (the same place that shows "You're registered!"). Change the two values per action.
window.dataLayer = window.dataLayer || [];
window.dataLayer.push({
  event: "tt_conversion",                           // always exactly this
  tt_event: "${exampleEvent}",   // which action happened (list below)
  tt_dedupe_key: String(registration.id)            // Unstop's own ID for this action
});`;

  const gtmEventTag = `<script>
  TrustTrack.track("{{DLV - tt_event}}", { dedupe_key: "{{DLV - tt_dedupe_key}}" });
</script>`;

  const cookieNode = `// Node.js (Express): read the Click ID that the tracker saved in a cookie
function trustTrackClickId(req) {
  const raw = req.cookies && req.cookies._tt_attr;     // needs the cookie-parser package
  if (!raw) return null;                               // student did not come from a partner link
  const entries = decodeURIComponent(raw).split("|").filter(Boolean);
  const last = entries[entries.length - 1];            // newest click is last
  return last ? last.split("~")[0] : null;             // e.g. "CLK_mx4abc..."
}`;

  const postbackNode = `// Node.js: call this AFTER the registration has been saved in Unstop's database
async function sendTrustTrackPostback({ clickId, event, dedupeKey, userIp, userAgent }) {
  if (!clickId) return;                                // not a referred student: nothing to send
  const res = await fetch("${postbackUrl}", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-TrustTrack-Key": process.env.TRUSTTRACK_POSTBACK_KEY   // secret key, kept on the server only
    },
    body: JSON.stringify({
      click_id: clickId,
      event: event,                                    // e.g. "${exampleEvent}"
      dedupe_key: String(dedupeKey),                   // Unstop's own registration ID
      user_ip: userIp,                                 // the STUDENT's IP (optional, helps fraud checks)
      user_agent: userAgent                            // the STUDENT's browser (optional)
    }),
    signal: AbortSignal.timeout(10000)
  });
  if (res.status >= 500 || res.status === 429) throw new Error("TrustTrack busy, retry later");
  return res.json();                                   // { status: "accepted", ... }
}

// Inside Unstop's registration handler, after saving:
sendTrustTrackPostback({
  clickId: trustTrackClickId(req),
  event: "${exampleEvent}",
  dedupeKey: registration.id,
  userIp: req.ip,
  userAgent: req.get("user-agent")
}).catch(err => console.error("TrustTrack postback failed", err));   // never block the student`;

  const postbackPython = `# Python: read the cookie and send the postback after the registration is saved
import os
from urllib.parse import unquote
import requests

def trusttrack_click_id(cookies):
    raw = cookies.get("_tt_attr")
    if not raw:
        return None
    entries = [e for e in unquote(raw).split("|") if e]
    return entries[-1].split("~")[0] if entries else None

def send_trusttrack_postback(click_id, event, dedupe_key, user_ip=None, user_agent=None):
    if not click_id:
        return None
    r = requests.post(
        "${postbackUrl}",
        headers={"X-TrustTrack-Key": os.environ["TRUSTTRACK_POSTBACK_KEY"]},
        json={"click_id": click_id, "event": event, "dedupe_key": str(dedupe_key),
              "user_ip": user_ip, "user_agent": user_agent},
        timeout=10,
    )
    if r.status_code >= 500 or r.status_code == 429:
        raise RuntimeError("TrustTrack busy, retry later")
    return r.json()`;

  const postbackTest = `curl -X POST "${postbackUrl}" \\
  -H "X-TrustTrack-Key: PASTE_YOUR_KEY_HERE" \\
  -H "Content-Type: application/json" \\
  -d '{"event": "${exampleEvent}", "test": true}'`;

  const consoleCheck = `TrustTrack.version          // should print "1.0.0"
TrustTrack.getClickId()     // should print "CLK_..." after opening a partner link, otherwise null`;
  const consoleTest = `TrustTrack.debug(true);
await TrustTrack.test("${exampleEvent}");
// expected answer: { status: "test_received" }`;

  return (
    <div className="mx-auto max-w-[1000px]">
      {/* intro */}
      <Card className="mb-8 rounded-[20px] p-6 md:p-8">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-[62ch]">
            <h2 className="text-[26px] font-extrabold tracking-tight text-navy">Connecting Unstop to TrustTrack</h2>
            <p className="mt-2 text-[15px] leading-relaxed text-ink-muted">
              Written for someone setting this up for the first time. Follow the steps in order. Every code block below already
              contains this system&apos;s real addresses, so it can be copied exactly as it is.
            </p>
          </div>
          <Button variant="outline" onClick={() => window.print()} className="print:hidden"><Printer />Print / save as PDF</Button>
        </div>

        <h3 className="mt-7 text-[16px] font-bold">How it works, in one minute</h3>
        <ol className="mt-3 grid gap-3 md:grid-cols-2">
          {[
            ["A partner shares their link", "For example on WhatsApp. The link points to TrustTrack, not directly to Unstop."],
            ["A student clicks it", "TrustTrack notes which partner sent them, gives the visit a unique Click ID, and forwards the student to the Unstop page within a fraction of a second."],
            ["Unstop's page remembers the Click ID", "A small script (the tracker) saves it in the student's browser for 30 days, even if they leave and come back."],
            ["The student registers", "Unstop's code tells TrustTrack “this registration succeeded”, together with the Click ID."],
            ["TrustTrack gives the credit", "It finds the partner from the Click ID, checks for duplicates and fraud, and adds the referral to the admin dashboard."],
            ["You approve, the partner earns", "After you approve it, the partner sees the referral and the money on their dashboard."],
          ].map(([t, d], i) => (
            <li key={t} className="flex gap-3 rounded-xl bg-canvas p-3">
              <span className="grid size-7 shrink-0 place-items-center rounded-full bg-navy text-[13px] font-bold text-white">{i + 1}</span>
              <div><b className="text-[14px]">{t}</b><p className="text-[13px] text-ink-muted">{d}</p></div>
            </li>
          ))}
        </ol>

        <h3 className="mt-7 text-[16px] font-bold">Words used in this guide</h3>
        <dl className="mt-2 grid gap-x-6 gap-y-2 text-[13px] md:grid-cols-2">
          {[
            ["Tracker", "The TrustTrack script that runs on unstop.com. It remembers which partner sent a student."],
            ["Click ID", "A unique code like CLK_mx4ab…, created every time someone opens a partner link."],
            ["Event", "A completed action you pay partners for, such as a quiz registration."],
            ["dedupe_key", "Unstop's own ID for the action (registration ID, user ID…). It stops the same action being counted twice."],
            ["Google Tag Manager (GTM)", "A Google tool for adding scripts to a website without changing its code. Unstop already uses it."],
            ["Postback", "Unstop's server reporting the action directly to TrustTrack, instead of the browser."],
          ].map(([w, d]) => <div key={w}><dt className="font-semibold">{w}</dt><dd className="text-ink-muted">{d}</dd></div>)}
        </dl>

        <h3 className="mt-7 text-[16px] font-bold">Your addresses</h3>
        <Table className="mt-2"><tbody>
          {[["Tracker script", data.tracker_url], ["Browser signals (pixel)", data.pixel_endpoint], ["Server signals (postback)", postbackUrl], ["Partner links start with", data.redirect_base]].map(([l, v]) => (
            <TR key={l}><TD className="w-56 text-ink-muted">{l}</TD><TD><K>{v}</K></TD></TR>))}
        </tbody></Table>
        {base.includes("onrender.com") && (
          <div className="mt-3"><Callout tone="warn" title="Decide on your permanent address first">
            These addresses end in <K>onrender.com</K>. Unstop will paste them into their website. If you plan to use your own domain
            (for example <K>track.yourcompany.com</K>), set it up in Render (Settings → Custom Domains) <b>before</b> Step 2. This page
            then updates automatically, and Unstop never needs to change their code later.
          </Callout></div>
        )}
      </Card>

      {/* step 1 */}
      <Step n={1} title="Prepare a campaign and a test link" who="You, in TrustTrack" time="10 minutes" done={neededEvents.length > 0}>
        <p>Before Unstop adds anything, TrustTrack needs to know what to pay for, and you need a link to test with.</p>
        <Do items={[
          <>Open <Link className="font-semibold text-navy underline" href="/admin/campaigns">Campaign Management</Link> and open (or create) your campaign.</>,
          <>Make sure the <UI>Destination URL</UI> is the clean Unstop page address, with nothing after the <K>?</K> except what Unstop needs. Example: <K>https://unstop.com/quiz/your-quiz-123456</K></>,
          <>Under <UI>Commission structure</UI>, add the events you pay for. For a quiz that is usually <K>competition_registration_completed</K>, and <K>signup_completed</K> if you also pay for new accounts.</>,
          <>Set the status to <UI>active</UI> and save.</>,
          <>Assign a test partner (or yourself as a test partner) to the campaign, log in as them, and copy their link from <UI>My Campaigns</UI>. You will use it in Steps 3 and 6.</>,
        ]} />
        <Card className="overflow-hidden">
          <Table><THead><tr><TH>Event name (use exactly this)</TH><TH>Send it when…</TH><TH>Your active campaigns that pay for it</TH></tr></THead><tbody>
            {events.map((e) => (
              <TR key={e.key}><TD><K>{e.key}</K></TD><TD className="text-[13px] text-ink-muted">{WHEN[e.key] || e.description}</TD>
                <TD className="text-[13px]">{paidBy[e.key]?.length ? paidBy[e.key].join(", ") : <span className="text-ink-faint">none, not needed yet</span>}</TD></TR>))}
          </tbody></Table>
        </Card>
        <Callout title="Tell Unstop which events to send">
          Only the events in the right-hand column with a campaign need to be set up by Unstop.
          {neededEvents.length > 0 && <> Right now that is: {neededEvents.map((e, i) => <span key={e.key}>{i > 0 && " and "}<K>{e.key}</K></span>)}.</>}
        </Callout>
      </Step>

      {/* step 2 */}
      <Step n={2} title="Put the tracker on every page of unstop.com" who="Unstop's developer or whoever manages their Google Tag Manager" time="15 minutes" done={pixelSeen}>
        <p>
          The tracker is the piece that notices a student arrived from a partner link and remembers it. It must be on <b>every</b> page,
          because a student can land on any page. Pick how Unstop wants to add it:
        </p>
        <Choice value={installVia} onChange={setInstallVia} options={[
          { value: "gtm", label: "Through Google Tag Manager", hint: "Recommended. Unstop already uses GTM, no website code changes." },
          { value: "code", label: "Directly in the website code", hint: "If the developer prefers to add it to the page template." },
        ]} />
        <CodeBlock code={globalSnippet} label="The tracker code (HTML)" />
        {installVia === "gtm" ? (
          <Do items={[
            <>Go to <K>tagmanager.google.com</K> and open the container for unstop.com.</>,
            <>Click <UI>Tags</UI> in the left menu, then <UI>New</UI>.</>,
            <>Name the tag <K>TrustTrack – tracker</K>.</>,
            <>Click <UI>Tag Configuration</UI> → choose <UI>Custom HTML</UI> → paste the code above into the box.</>,
            <>Click <UI>Triggering</UI> → choose <UI>All Pages</UI> (type “Page View”). Do <b>not</b> pick any other trigger for this tag.</>,
            <>Click <UI>Save</UI>.</>,
            <>Click <UI>Preview</UI> (top right), enter <K>https://unstop.com</K> and check that “TrustTrack – tracker” shows under <UI>Tags Fired</UI> on every page you open.</>,
            <>Click <UI>Submit</UI> → <UI>Publish</UI>. It is now live for everyone.</>,
          ]} />
        ) : (
          <Do items={[
            <>Find the shared page template that every unstop.com page uses (the file that contains the <K>&lt;head&gt;</K> section). In Next.js this is usually the root layout; in other setups the main HTML template.</>,
            <>Paste the code above just before the closing <K>&lt;/head&gt;</K> tag.</>,
            <>If the site is a single-page app (React, Angular, Vue…), add it once in the app shell. Page changes inside the app need nothing extra.</>,
            <>Deploy the website as usual.</>,
          ]} />
        )}
        <LineByLine rows={[
          ["window.TrustTrackConfig = {…}", "Settings for the tracker: where to send signals (endpoint) and which domain to remember the Click ID on."],
          ['endpoint: "' + trackerEndpoint + '"', "This system's address. Signals and the script come from here."],
          ['cookieDomain: ".unstop.com"', "Remembers the Click ID across all Unstop subdomains (unstop.com, www.unstop.com, …)."],
          ["debug: false", "Keep false on the live site. Set it to true only while testing, to see what the tracker does in the browser console."],
          ["window.TrustTrack = … q: [] …", "A safety net: if Unstop calls TrustTrack.track() before the script has loaded, the call waits in a queue instead of failing."],
          ['<script src="…/v1/trusttrack.js" async>', "Loads the tracker in the background. “async” means it never slows the page down. “v1” means bug fixes reach Unstop automatically."],
        ]} />
        <Callout tone="good" title="What the tracker stores">
          Only random IDs: the Click ID and a timestamp, in the student&apos;s browser (cookie <K>_tt_attr</K> and local storage).
          No names, emails or phone numbers. If TrustTrack is ever down, unstop.com keeps working normally.
        </Callout>
        <Callout tone="warn" title="If unstop.com uses a Content Security Policy">
          Their developer must allow this address, or browsers silently block the tracker: add <K>{base}</K> to
          <K>script-src</K>, <K>img-src</K> and <K>connect-src</K>.
        </Callout>
      </Step>

      {/* step 3 */}
      <Step n={3} title="Check the tracker is working" who="Anyone, in a web browser" time="5 minutes" done={pixelSeen}>
        <Do items={[
          <>Open a <UI>private / incognito</UI> window and paste the test partner link from Step 1.</>,
          <>You land on the Unstop page. Press <UI>F12</UI> (on Mac: <UI>Cmd + Option + I</UI>) and click the <UI>Console</UI> tab.</>,
          <>Type the two lines below, pressing Enter after each:</>,
        ]} />
        <CodeBlock code={consoleCheck} label="Browser console" />
        <Table><THead><tr><TH>You see</TH><TH>It means</TH></tr></THead><tbody>
          <TR><TD><K>&quot;1.0.0&quot;</K> and <K>&quot;CLK_…&quot;</K></TD><TD>✅ Working. The tracker is installed and caught the partner&apos;s click.</TD></TR>
          <TR><TD><K>TrustTrack is not defined</K></TD><TD>The tracker is not on this page. Recheck Step 2 (trigger must be All Pages; GTM must be published).</TD></TR>
          <TR><TD><K>&quot;1.0.0&quot;</K> but <K>null</K></TD><TD>The tracker loaded, but the Click ID was lost on the way. Usually an Unstop redirect removed the <K>?tt_click_id=…</K> part of the address. The redirect must keep it.</TD></TR>
        </tbody></Table>
        <p className="text-[13px] text-ink-muted">
          Tip: the address bar loses <K>?tt_click_id=…</K> after a second. That&apos;s normal: the tracker tidies the address once it has saved the ID.
        </p>
      </Step>

      {/* step 4 */}
      <Step n={4} title="Report each successful action" who="Unstop's developer" time="15–30 minutes per event" done={verifiedCount > 0 || postbackSeen}>
        <p>
          Now Unstop must tell TrustTrack when a student <b>actually completes</b> something, for example when a quiz registration is
          confirmed. This is the only part that needs a developer to find the right spot in Unstop&apos;s code.
        </p>
        <Callout tone="warn" title="The golden rule">
          Send the event only <b>after Unstop&apos;s system has confirmed success</b>: where the “You&apos;re registered!” message is shown, never
          when a page opens, never on the button click. Sending it on page open counts every visitor as a registration.
        </Callout>
        <p><b>About <K>dedupe_key</K>:</b> always send Unstop&apos;s own ID for that action ({Object.entries(DEDUPE).slice(0, 3).map(([, v]) => v).join(", ")}, …).
          If the same registration is reported twice (page refresh, retry, double click), TrustTrack sees the same key and counts it once.
          Never use a random number or the current time.</p>
        <p>There are two ways to send events. Most teams use the browser method first; the server method is more reliable (ad blockers can&apos;t stop it). They can also be used together: the same <K>dedupe_key</K> is never counted twice.</p>
        <Choice value={eventsVia} onChange={setEventsVia} options={[
          { value: "browser", label: "From the browser (pixel)", hint: "Simplest. Done in GTM or website code." },
          { value: "server", label: "From Unstop's server (postback)", hint: "Most reliable. Needs backend work and a secret key." },
        ]} />

        {eventsVia === "browser" ? (<>
          <Choice value={browserVia} onChange={setBrowserVia} options={[
            { value: "gtm", label: "Using Google Tag Manager", hint: "One small line in the website, the rest in GTM. Handles all events with one tag." },
            { value: "code", label: "Directly in the website code", hint: "One line at each success point." },
          ]} />
          {browserVia === "gtm" ? (<>
            <h3 className="text-[16px] font-bold">Part A: one line in Unstop&apos;s website, at each success point</h3>
            <p>GTM cannot know by itself when a registration succeeded, so the website has to say so. Add this where the success message appears:</p>
            <CodeBlock code={dataLayerPush} label="JavaScript, in Unstop's website" />
            <h3 className="text-[16px] font-bold">Part B: set up GTM once (it then handles every event)</h3>
            <Do items={[
              <><UI>Variables</UI> → under “User-Defined Variables” click <UI>New</UI> → <UI>Variable Configuration</UI> → <UI>Data Layer Variable</UI>. Data Layer Variable Name: <K>tt_event</K>. Save it with the name <K>DLV - tt_event</K>.</>,
              <>Repeat for a second variable: name <K>tt_dedupe_key</K>, saved as <K>DLV - tt_dedupe_key</K>.</>,
              <><UI>Triggers</UI> → <UI>New</UI> → <UI>Trigger Configuration</UI> → <UI>Custom Event</UI>. Event name: <K>tt_conversion</K>. Fires on: <UI>All Custom Events</UI>. Save as <K>TrustTrack – conversion</K>.</>,
              <><UI>Tags</UI> → <UI>New</UI> → <UI>Custom HTML</UI>, paste the code below, trigger <K>TrustTrack – conversion</K>. Save as <K>TrustTrack – send event</K>.</>,
              <><UI>Preview</UI>, complete a real registration on the site, and check “TrustTrack – send event” fired once. Then <UI>Submit</UI> → <UI>Publish</UI>.</>,
            ]} />
            <CodeBlock code={gtmEventTag} label="GTM Custom HTML tag" />
            <LineByLine rows={[
              ['event: "tt_conversion"', "The signal GTM listens for. It's always the same, whatever the action."],
              ["tt_event", "Which action happened. Must be exactly one of the event names from Step 1."],
              ["tt_dedupe_key", "Unstop's ID for this action, so it's never counted twice."],
              ["{{DLV - tt_event}}", "GTM replaces this with the value the website pushed."],
            ]} />
            <Callout tone="warn" title="Remove the old “conversion on page open” setup">
              If GTM has a tag that calls <K>TrustTrack.track(…)</K> with a <UI>Page View</UI> trigger or a URL-contains-click-ID trigger,
              delete that tag (keep the “TrustTrack – tracker” tag from Step 2). Otherwise every visit is counted as a registration.
            </Callout>
          </>) : (<>
            <p>The developer adds one line in the code that runs when Unstop&apos;s server answers “success”. Example for a quiz:</p>
            <CodeBlock code={codeExample} label="JavaScript, in Unstop's website" />
            <p>The same pattern for each event, with its own ID:</p>
            <CodeBlock label="One line per event" code={events.map((e) =>
              `TrustTrack.track("${e.key}", { dedupe_key: String(${DEDUPE[e.key]?.replace(/^the /, "").replace(/[^a-z]+/gi, "_") || "record_id"})${e.key === "payment_completed" ? ", value: amountInRupees" : ""} });`).join("\n")} />
            <LineByLine rows={[
              ["TrustTrack.track(…)", "Sends the signal to TrustTrack, together with the Click ID saved in Step 2. It runs in the background and never blocks the page."],
              ['"' + exampleEvent + '"', "Which action happened. Must match an event name from Step 1 exactly."],
              ["dedupe_key", "Unstop's own ID for this action. Same ID = counted once."],
              ["value (payments only)", "The amount in rupees, used for campaigns that pay a percentage of the sale."],
            ]} />
            <Callout title="If the registration fails">
              Put the line after the success check. If Unstop&apos;s server returns an error, the code never reaches the line, so nothing is sent. That&apos;s what you want.
            </Callout>
          </>)}
        </>) : (<>
          <Do items={[
            <>Create a secret key: switch to the <UI>Status &amp; logs</UI> tab → <UI>Postback keys</UI> → <UI>Create key</UI>. Copy it straight away (it&apos;s shown only once).
              {activeKeys > 0 ? <> You have <b>{activeKeys}</b> active key{activeKeys > 1 ? "s" : ""}.</> : <> You don&apos;t have a key yet.</>}</>,
            <>Send the key to Unstop&apos;s developer privately (direct message, not a group). They store it on their server as <K>TRUSTTRACK_POSTBACK_KEY</K>. It must never go into website code.</>,
            <>The developer reads the Click ID from the cookie the tracker saved (Step 2 must be done), using the first function below.</>,
            <>After a registration is saved in Unstop&apos;s database, the server calls the second function.</>,
          ]} />
          <CodeBlock code={cookieNode} label="Node.js: get the Click ID" />
          <CodeBlock code={postbackNode} label="Node.js: send the postback" />
          <details className="rounded-xl border border-line bg-surface">
            <summary className="cursor-pointer px-4 py-3 text-[14px] font-semibold">Python version</summary>
            <div className="px-4 pb-4"><CodeBlock code={postbackPython} label="Python" /></div>
          </details>
          <LineByLine rows={[
            ["_tt_attr cookie", "Saved by the tracker on .unstop.com. It holds the student's Click IDs, newest last, e.g. CLK_a~1764…|CLK_b~1764…"],
            ["X-TrustTrack-Key", "Proves the request really comes from Unstop. Wrong or missing key = rejected (401)."],
            ["user_ip / user_agent", "The student's details (not the server's). Optional, but they help catch bots and fake sign-ups."],
            ["status in the answer", "accepted = counted; duplicate_event = already counted (fine); missing_click_id = not a referred student (fine)."],
          ]} />
          <Callout title="Retries are safe">
            Send the postback in the background. If TrustTrack answers with an error 5xx or 429, or doesn&apos;t answer, retry later (for example after 1, 5 and 30 minutes) with the same <K>dedupe_key</K>. It can never be counted twice.
          </Callout>
          <p className="text-[13px] text-ink-muted">Full developer reference: <a className="text-navy underline" href="https://github.com/anantnothere/unstoptrack/blob/main/docs/UNSTOP_SERVER_POSTBACK_GUIDE.md" target="_blank" rel="noreferrer">UNSTOP_SERVER_POSTBACK_GUIDE.md</a></p>
        </>)}

        <h3 className="pt-2 text-[16px] font-bold">Where each event goes</h3>
        <Card className="overflow-hidden"><Table><THead><tr><TH>Event</TH><TH>Put it where…</TH><TH>dedupe_key</TH><TH>Status</TH></tr></THead><tbody>
          {events.map((e) => (
            <TR key={e.key}><TD><K>{e.key}</K></TD><TD className="text-[13px] text-ink-muted">{e.placement_hint || WHEN[e.key]}</TD>
              <TD className="text-[13px]">{DEDUPE[e.key] || "Unstop's record ID"}</TD>
              <TD><StatusBadge status={e.install_status} label={e.install_status === "verified" ? "Received" : e.install_status === "receiving_errors" ? "Errors" : "Nothing yet"} /></TD></TR>))}
        </tbody></Table></Card>
      </Step>

      {/* step 5 */}
      <Step n={5} title="Test that events arrive" who="Unstop's developer, then you" time="10 minutes" done={verifiedCount > 0 || postbackSeen}>
        <h3 className="text-[16px] font-bold">Quick test (creates nothing)</h3>
        <p>In the browser console on any unstop.com page:</p>
        <CodeBlock code={consoleTest} label="Browser console" />
        <p>For the server method, run this from the developer&apos;s computer or server (replace the key):</p>
        <CodeBlock code={postbackTest} label="Terminal" />
        <p>Both answer <K>test_received</K>, and the event turns to <StatusBadge status="verified" label="Received" /> in the Step 4 table and on the <UI>Status &amp; logs</UI> tab.</p>
        <h3 className="text-[16px] font-bold">Real test</h3>
        <Do items={[
          <>Open the test partner link from Step 1 in a private window.</>,
          <>Complete a real registration on Unstop (a test account is fine).</>,
          <>Within a minute, the referral appears in <Link className="font-semibold text-navy underline" href="/admin/conversions">Conversions</Link> under the test partner and the right campaign, as <StatusBadge status="pending" />.</>,
          <>Refresh the success page a few times: there must still be only <b>one</b> conversion.</>,
          <>Open the site normally (not through a partner link) and register again: nothing new should appear, because that student wasn&apos;t referred.</>,
        ]} />
        <h3 className="text-[16px] font-bold">What the results mean</h3>
        <p className="text-[13px] text-ink-muted">Shown in <UI>Status &amp; logs → Pixel request log</UI>, and in the server&apos;s answer.</p>
        <Card className="overflow-hidden"><Table><THead><tr><TH>Result</TH><TH>Meaning</TH><TH>What to do</TH></tr></THead><tbody>
          {[
            ["accepted", "Counted as a referral", "Nothing, it works"],
            ["test_received", "Test signal arrived", "Nothing, installation is fine"],
            ["duplicate_event", "Same action sent again", "Nothing, it was counted once"],
            ["missing_click_id", "Student didn't come from a partner link (or it was lost)", "Normal for organic visitors. If it happens for test links, see Step 3"],
            ["invalid_click_id", "The Click ID was changed, cut off or unknown", "Make sure the code passes it unchanged"],
            ["not_configured", "This campaign doesn't pay for that event", "Add the event to the campaign (Step 1) or send the right event name"],
            ["invalid_event_type", "The event name is misspelt", "Use a name from the Step 1 table exactly"],
            ["duplicate_conversion", "Same visit, same event, but a different dedupe_key", "The dedupe_key must be Unstop's stable ID, not random"],
            ["expired", "The registration came more than 30 days after the click", "Normal; it can't be credited"],
          ].map(([r, m, w]) => <TR key={r}><TD><K>{r}</K></TD><TD className="text-[13px]">{m}</TD><TD className="text-[13px] text-ink-muted">{w}</TD></TR>)}
        </tbody></Table></Card>
      </Step>

      {/* step 6 */}
      <Step n={6} title="Go live" who="You" time="15 minutes" done={null}>
        <Do items={[
          <>Upgrade Render from the free plan before real traffic: the free backend sleeps when idle, so the first partner click can take about 50 seconds and students give up. The free database is also deleted after 30 days.</>,
          <>Reject any test conversions in <Link className="font-semibold text-navy underline" href="/admin/conversions">Conversions</Link>, so partners are not paid for them.</>,
          <>Approve real referrals regularly. Partners only see a referral, and its money, after you approve it.</>,
          <>Check the <UI>Status &amp; logs</UI> tab during the first days: most results should be <K>accepted</K> or <K>missing_click_id</K>.</>,
        ]} />
        <Callout tone="good" title="Done">
          From now on, every successful registration that came through a partner link appears in TrustTrack automatically.
        </Callout>
      </Step>

      {/* troubleshooting */}
      <Card className="rounded-[20px] p-6">
        <h2 className="text-[20px] font-extrabold tracking-tight text-navy">If something isn&apos;t working</h2>
        <Table className="mt-3"><THead><tr><TH>Problem</TH><TH>Likely cause</TH><TH>Fix</TH></tr></THead><tbody>
          {[
            ["Every visit shows up as a conversion", "An event fires on page load", "Delete the page-load tag in GTM; send events only on success (Step 4)"],
            ["No events arrive at all", "Tracker missing, GTM not published, or blocked by security settings", "Step 3 check; publish GTM; add the address to the Content Security Policy"],
            ["Events arrive but always missing_click_id", "Click ID lost in a redirect, or the student opened the site in another browser or the app", "Keep ?tt_click_id in redirects; test in one browser"],
            ["Registrations in the Unstop mobile app aren't counted", "The browser tracker can't see inside the app", "The app must pass the Click ID to Unstop's server and use the postback (Step 4)"],
            ["Some conversions are missing", "Ad blockers stop the browser signal", "Add the server postback as a backup (Step 4)"],
            ["The first click on a link is very slow", "Free Render plan is asleep", "Upgrade the plan (Step 6)"],
          ].map(([p, c, f]) => <TR key={p}><TD className="text-[13px] font-medium">{p}</TD><TD className="text-[13px] text-ink-muted">{c}</TD><TD className="text-[13px]">{f}</TD></TR>)}
        </tbody></Table>
        <p className="mt-4 text-[13px] text-ink-muted">
          Last signal from the browser tracker: <b>{timeAgo(data.by_source?.pixel?.last)}</b>. Last server postback: <b>{timeAgo(data.by_source?.postback?.last)}</b>.
          {" "}Events with signals received: <b>{verifiedCount}</b> of {events.length}.
        </p>
      </Card>
      <div className="h-10" />
    </div>
  );
}
