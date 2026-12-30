// The words on bills, EOBs and plan documents, in plain language. The data lives
// in terms.json so the chat agent's explain_term tool reads the same definitions;
// each term keeps the name docs/glossary.md gives it and says where its meaning
// comes from. Examples are invented.
import data from "./terms.json";

export type SourceId = keyof typeof data.sources;
export type GroupId = keyof typeof data.groups;
export type TermId = keyof typeof data.terms;

export interface GlossaryTerm {
  name: string;
  group: GroupId;
  /** Other names for the same thing, as plans and providers write them. */
  aka?: string[];
  /** One or two plain sentences: what the tip shows. */
  short: string;
  /** More detail or an invented example, on the glossary page only. */
  more?: string;
  source: SourceId;
  related?: TermId[];
}

/** Where a meaning comes from; `url` is empty for Amicus's own wording. */
export const SOURCES: Record<SourceId, { label: string; url: string }> = data.sources;
export const GROUPS: Record<GroupId, string> = data.groups;
// terms.test.ts checks every group, source and related id names a real one.
export const TERMS = data.terms as Record<TermId, GlossaryTerm>;
export const termIds = Object.keys(TERMS) as TermId[];

/** The glossary page's address for a term. */
export const termHref = (id: TermId) => `/glossary#${id}`;
