// The safe Markdown subset an assistant's reply is shown in, parsed without React
// so it is tested on its own: paragraphs, **bold**, *italic*, lists, tables,
// `code` and links to https URLs. Everything else, raw HTML included, stays the
// text it was written as; Markdown.tsx renders only React text nodes and the
// elements these name. A heading reads as a bold line. Ported from Koach
// (src/components/markdownBlocks.ts), without its links to app screens.
//
// Every pattern here runs on each piece of a reply, so none may backtrack
// badly: no two adjacent quantifiers over the same characters.

export type Inline =
  | { t: "text"; v: string }
  | { t: "code"; v: string }
  | { t: "strong"; c: Inline[] }
  | { t: "em"; c: Inline[] }
  | { t: "link"; href: string; c: Inline[] };

export type Align = "left" | "center" | "right" | null;

export type Block =
  | { kind: "paragraph"; lines: string[] }
  | { kind: "heading"; text: string }
  | { kind: "list"; ordered: boolean; start: number; items: string[] }
  | { kind: "table"; header: string[]; align: Align[]; rows: string[][] };

export function httpsUrl(raw: string): string | null {
  try {
    const url = new URL(raw);
    return url.protocol === "https:" ? url.href : null;
  } catch {
    return null;
  }
}

// --- links ---------------------------------------------------------------------

const LINK_SOURCE = String.raw`\[(?<label>[^\]\n]+)\]\((?<target>[^)\s]+)\)|(?<bare>https:\/\/[^\s<>()[\]]+)`;
const TRAILING_PUNCTUATION = /[.,;:!?'"]+$/;
const LOOKS_LIKE_URL = /^\s*(https?:|www\.)/i;

type Found = { node: Inline; end: number };

/**
 * A link match as a node, or null when it is no link: a target that is not an
 * https URL stays the text it was written as. A label that looks like a URL
 * shows where the link goes, so it can't pose as another address.
 */
function link(
  groups: Record<string, string | undefined>,
  start: number,
  whole: string,
  label: (text: string) => Inline[],
): Found | null {
  if (groups.bare !== undefined) {
    const bare = groups.bare.replace(TRAILING_PUNCTUATION, "");
    const href = httpsUrl(bare);
    return href
      ? { node: { t: "link", href, c: [{ t: "text", v: bare }] }, end: start + bare.length }
      : null;
  }
  const text = groups.label ?? "";
  const target = groups.target ?? "";
  const href = httpsUrl(target);
  if (!href) return null;
  const c =
    LOOKS_LIKE_URL.test(text) && httpsUrl(text.trim()) !== href
      ? [{ t: "text" as const, v: href }]
      : label(text);
  return { node: { t: "link", href, c }, end: start + whole.length };
}

function scan(
  text: string,
  pattern: RegExp,
  each: (match: RegExpMatchArray) => Found | null,
): Inline[] {
  const out: Inline[] = [];
  let last = 0;
  for (const match of text.matchAll(pattern)) {
    const start = match.index ?? 0;
    if (start < last) continue;
    const found = each(match);
    if (!found) continue;
    if (start > last) out.push({ t: "text", v: text.slice(last, start) });
    out.push(found.node);
    last = found.end;
  }
  if (last < text.length) out.push({ t: "text", v: text.slice(last) });
  return out;
}

// --- inline Markdown ---------------------------------------------------------------

const INLINE = new RegExp(
  [
    String.raw`\x60(?<code>[^\x60\n]+)\x60`,
    String.raw`\*\*\*(?=\S)(?<both>[^*\n]*[^\s*])\*\*\*`,
    String.raw`\*\*(?=\S)(?<bold>[^\n]*?\S)\*\*`,
    LINK_SOURCE,
    String.raw`(?<![\w*])\*(?=[^\s*])(?<italic>(?:[^*\n]|\*\*[^*\n]+\*\*)*?[^\s*])\*(?![\w*])`,
    String.raw`(?<![\w_])_(?=[^\s_])(?<underscored>[^_\n]*?[^\s_])_(?![\w_])`,
  ].join("|"),
  "g",
);

/** Past this, a paragraph is plain text: its patterns are not worth the time. */
const MAX_INLINE = 4000;

/** A line's inline Markdown; `links` false inside a link's own label. */
export function inline(text: string, withLinks = true): Inline[] {
  if (text.length > MAX_INLINE) return [{ t: "text", v: text }];
  return scan(text, INLINE, (m) => {
    const g = m.groups ?? {};
    const start = m.index ?? 0;
    const end = start + m[0].length;
    if (g.code !== undefined) return { node: { t: "code", v: g.code }, end };
    if (g.both !== undefined)
      return { node: { t: "strong", c: [{ t: "em", c: inline(g.both, withLinks) }] }, end };
    if (g.bold !== undefined) return { node: { t: "strong", c: inline(g.bold, withLinks) }, end };
    const italic = g.italic ?? g.underscored;
    if (italic !== undefined) return { node: { t: "em", c: inline(italic, withLinks) }, end };
    return withLinks ? link(g, start, m[0], (label) => inline(label, false)) : null;
  });
}

// --- blocks --------------------------------------------------------------------------

const ITEM = /^\s{0,6}([-*+]|\d{1,9}[.)])\s+(.*)$/;
const HEADING = /^ {0,3}#{1,6}[ \t]+(.*)$/;
const SEPARATOR_CELL = /^:?-{3,}:?$/;

/** A heading's words, without the closing #s some write after them. */
function headingText(raw: string): string {
  let end = raw.trimEnd().length;
  let hashes = end;
  while (hashes > 0 && raw[hashes - 1] === "#") hashes--;
  if (hashes < end && (hashes === 0 || /\s/.test(raw[hashes - 1]))) end = hashes;
  return raw.slice(0, end).trim();
}

/** A table row's cells: outer pipes dropped, `\|` kept as a pipe. */
function cells(line: string): string[] {
  const inner = line
    .trim()
    .replace(/^\|/, "")
    .replace(/(?<!\\)\|$/, "");
  return inner.split(/(?<!\\)\|/).map((c) => c.trim().replace(/\\\|/g, "|"));
}

function isSeparator(line: string): boolean {
  return line.includes("|") && cells(line).every((c) => SEPARATOR_CELL.test(c));
}

function startsTable(lines: string[], at: number): boolean {
  const next = lines[at + 1];
  return (
    lines[at].includes("|") &&
    next !== undefined &&
    isSeparator(next) &&
    cells(lines[at]).length === cells(next).length
  );
}

function alignOf(cell: string): Align {
  const left = cell.startsWith(":");
  const right = cell.endsWith(":");
  return left && right ? "center" : right ? "right" : left ? "left" : null;
}

const blank = (line: string) => line.trim() === "";

/** The reply's blocks. */
export function blocks(text: string): Block[] {
  const lines = text.replace(/\r\n?/g, "\n").split("\n");
  const found: Block[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (blank(line)) {
      i++;
      continue;
    }
    const start = i;
    const heading = HEADING.exec(line);
    const item = ITEM.exec(line);
    if (heading) {
      i++;
      found.push({ kind: "heading", text: headingText(heading[1]) });
    } else if (startsTable(lines, i)) {
      const header = cells(line);
      const align = cells(lines[i + 1]).map(alignOf);
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && !blank(lines[i]) && lines[i].includes("|")) {
        const row = cells(lines[i]);
        rows.push(header.map((_, n) => row[n] ?? ""));
        i++;
      }
      found.push({ kind: "table", header, align, rows });
    } else if (item) {
      const ordered = /\d/.test(item[1]);
      const items: string[] = [];
      while (i < lines.length && !blank(lines[i])) {
        const next = ITEM.exec(lines[i]);
        if (next) {
          if (/\d/.test(next[1]) !== ordered) break;
          items.push(next[2]);
        } else if (/^\s/.test(lines[i]) && items.length > 0) {
          // An indented line carries on the item before it.
          items[items.length - 1] += ` ${lines[i].trim()}`;
        } else break;
        i++;
      }
      found.push({
        kind: "list",
        ordered,
        start: ordered ? Number.parseInt(item[1], 10) : 1,
        items,
      });
    } else {
      i++;
      while (
        i < lines.length &&
        !blank(lines[i]) &&
        !ITEM.test(lines[i]) &&
        !HEADING.test(lines[i]) &&
        !startsTable(lines, i)
      )
        i++;
      found.push({ kind: "paragraph", lines: lines.slice(start, i) });
    }
  }
  return found;
}
