import type { ReactNode } from "react";
import { type Block, type Inline, blocks, inline } from "./markdownBlocks";

// An assistant's reply in the safe Markdown subset parsed by ./markdownBlocks.
// Only React text nodes and the elements below are rendered, so HTML in a reply
// stays text. Its look is under .kit .md in kit.css.

/** Parsed inline text as React nodes: text nodes and the elements it names. */
function nodes(parts: Inline[]): ReactNode[] {
  // A part has no identity but its place.
  return parts.map((part, place) => {
    const key = `${part.t}-${place}`;
    switch (part.t) {
      case "text":
        return part.v;
      case "code":
        return <code key={key}>{part.v}</code>;
      case "strong":
        return <strong key={key}>{nodes(part.c)}</strong>;
      case "em":
        return <em key={key}>{nodes(part.c)}</em>;
      case "link":
        return (
          <a key={key} href={part.href} target="_blank" rel="noopener noreferrer nofollow">
            {nodes(part.c)}
          </a>
        );
    }
  });
}

const text = (line: string) => nodes(inline(line));

function BlockView({ block }: { block: Block }) {
  switch (block.kind) {
    case "paragraph":
      return <p>{text(block.lines.join("\n"))}</p>;
    case "heading":
      return (
        <p>
          <strong>{text(block.text)}</strong>
        </p>
      );
    case "list": {
      const items = block.items.map((item, n) => (
        // biome-ignore lint/suspicious/noArrayIndexKey: items have no identity but their place
        <li key={n}>{text(item)}</li>
      ));
      return block.ordered ? (
        <ol start={block.start === 1 ? undefined : block.start}>{items}</ol>
      ) : (
        <ul>{items}</ul>
      );
    }
    case "table":
      return (
        <div className="md-table">
          <table>
            <thead>
              <tr>
                {block.header.map((cell, n) => (
                  // biome-ignore lint/suspicious/noArrayIndexKey: a column is its place
                  <th key={n} scope="col" style={{ textAlign: block.align[n] ?? undefined }}>
                    {text(cell)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {block.rows.map((row, r) => (
                // biome-ignore lint/suspicious/noArrayIndexKey: a row is its place
                <tr key={r}>
                  {row.map((cell, n) => (
                    // biome-ignore lint/suspicious/noArrayIndexKey: a column is its place
                    <td key={n} style={{ textAlign: block.align[n] ?? undefined }}>
                      {text(cell)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
  }
}

/** A reply from a model, as Markdown. */
export function Markdown({ text: source }: { text: string }) {
  return (
    <div className="md">
      {blocks(source).map((block, n) => (
        // biome-ignore lint/suspicious/noArrayIndexKey: a block is its place
        <BlockView key={n} block={block} />
      ))}
    </div>
  );
}
