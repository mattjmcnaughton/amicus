/**
 * Bug reports: what a report carries besides its note.
 *
 * Only allowlisted diagnostics, kept in this tab's memory and sent only with a
 * report: API calls as method, path template, status and time, and the class
 * names of uncaught errors. Never page text, URLs with IDs or names, query
 * strings, bodies or error messages, which can quote amounts, providers and
 * people. The API checks the same allowlist (REPORT_PATH in dtos).
 */

import type { Screen } from "../Shell";

export type ReportKind = "bug" | "idea" | "fix";
export interface ApiCall {
  method: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  path: string;
  status: number | null;
  ms: number;
}
export interface ReportContext {
  screen: Screen;
  build: string;
  viewport: { width: number; height: number; pixel_ratio: number };
  user_agent: string;
  api: ApiCall[];
  errors: { name: string }[];
}

// Route words, as in REPORT_COLLECTIONS and REPORT_WORDS in src/amicus/dtos.
// A collection's next segment is always a value, such as a person's name in
// /people/{name}; tests/unit/test_report_paths.py fails when these drift.
const COLLECTIONS = [
  "agent-keys",
  "agent-writes",
  "bug-reports",
  "conversations",
  "documents",
  "entities",
  "expenses",
  "members",
  "payments",
  "people",
  "plans",
  "proposals",
  "providers",
  "reimbursements",
  "requests",
  "visits",
];
const WORDS = [
  "access-requests",
  "agent-settings",
  "apply",
  "approve",
  "auth",
  "callback",
  "chat-settings",
  "checkin-schedule",
  "claim",
  "confirm",
  "coverage",
  "decline",
  "deny",
  "discard",
  "file",
  "login",
  "logout",
  "messages",
  "model-key",
  "oauth",
  "onboarding",
  "service-lines",
  "session",
];
const C = COLLECTIONS.join("|");
const PATH = new RegExp(`^/api(/(${WORDS.join("|")})|/(${C})/(:id|:value))*(/(${C}))?$`);
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const NAME = /^[A-Za-z][A-Za-z0-9_]{0,63}$/;
const METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"] as const;

/** An API path with every value replaced, or null when it can't be made safe. */
export function pathTemplate(url: string): string | null {
  const parts = url.split(/[?#]/)[0].split("/").slice(1);
  if (parts[0] !== "api") return null;
  const out = ["", "api"];
  for (let i = 1; i < parts.length; i++) {
    const part = parts[i];
    if (COLLECTIONS.includes(parts[i - 1]) && out[out.length - 1] === parts[i - 1]) {
      out.push(UUID.test(part) ? ":id" : ":value");
    } else {
      out.push(part);
    }
  }
  const path = out.join("/");
  return PATH.test(path) ? path : null;
}

const calls: ApiCall[] = [];
const errors: { name: string }[] = [];
const keep = <T>(list: T[], item: T, size: number) => {
  list.push(item);
  if (list.length > size) list.shift();
};

/** Called for each API call; the latest 20 are kept. */
export function recordCall(method: string, url: string, status: number | null, ms: number) {
  const path = pathTemplate(url);
  const verb = METHODS.find((m) => m === method.toUpperCase());
  if (!path || !verb) return;
  keep(
    calls,
    { method: verb, path, status, ms: Math.max(0, Math.min(600_000, Math.round(ms))) },
    20,
  );
}

function recordError(error: unknown) {
  const name = error instanceof Error ? error.name : "";
  keep(errors, { name: NAME.test(name) ? name : "Error" }, 10);
}

let started = false;
/** Keeps the class names of uncaught errors from now on. */
export function startDiagnostics() {
  if (started || typeof window === "undefined") return;
  started = true;
  window.addEventListener("error", (event) => recordError(event.error));
  window.addEventListener("unhandledrejection", (event) => recordError(event.reason));
}

const sha = import.meta.env.VITE_BUILD_SHA;
export const BUILD: string = typeof sha === "string" && /^[0-9a-f]{7,40}$/.test(sha) ? sha : "dev";

export function reportContext(screen: Screen): ReportContext {
  return {
    screen,
    build: BUILD,
    viewport: {
      width: Math.min(20_000, window.innerWidth),
      height: Math.min(20_000, window.innerHeight),
      pixel_ratio: Math.min(8, Math.max(0.25, window.devicePixelRatio || 1)),
    },
    user_agent: navigator.userAgent.slice(0, 300),
    api: calls.map((call) => ({ ...call })),
    errors: errors.map((error) => ({ ...error })),
  };
}
