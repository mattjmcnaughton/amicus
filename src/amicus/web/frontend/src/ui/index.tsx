import type { ReactNode } from "react";
import "./amicus.css";

export function Chip({ tone = "grey", children }: { tone?: string; children: ReactNode }) {
  return <span className={`chip ${tone}`}>{children}</span>;
}

/** Marks a feature the MVP won't build yet. */
export function Soon({ label = "soon" }: { label?: string }) {
  return <span className="soon">{label}</span>;
}

/** Frames a story with the app's root class. `highlightSoon` outlines every coming-soon item. */
export function Frame({
  highlightSoon,
  children,
}: { highlightSoon?: boolean; children: ReactNode }) {
  return <div className={`am${highlightSoon ? " hl" : ""}`}>{children}</div>;
}
