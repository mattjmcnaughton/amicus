/**
 * Bug reports: what a report carries besides its note.
 *
 * Only allowlisted diagnostics, kept in this tab's memory and sent only with a
 * report: API calls as method, path, status and time, and the class names of
 * uncaught errors. Never page text, query strings, bodies or error messages,
 * which can quote amounts, providers and people. A path can hold an ID or a
 * name, as in /people/{name}; it goes only to Amicus, which stores the route's
 * template instead (services/bug_reports).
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

const NAME = /^[A-Za-z][A-Za-z0-9_]{0,63}$/;
const METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"] as const;

/** An API path without its query string or fragment, or null for anything else. */
export function apiPath(url: string): string | null {
  const path = url.split(/[?#]/)[0];
  return path.startsWith("/api/") && path.length <= 500 && !/\s/.test(path) ? path : null;
}

const calls: ApiCall[] = [];
const errors: { name: string }[] = [];
const keep = <T>(list: T[], item: T, size: number) => {
  list.push(item);
  if (list.length > size) list.shift();
};

/** Called for each API call; the latest 20 are kept. */
export function recordCall(method: string, url: string, status: number | null, ms: number) {
  const path = apiPath(url);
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
