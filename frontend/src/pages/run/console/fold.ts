// Console entries (as the server sends them: only what a person needs, see backend console.PageView) → the blocks
// the conversation shows: your messages, Claude's replies and questions, short progress lines, results and plain
// problems. Streamed text is gathered until Claude's message replaces it. Every block's key is the index of its first
// entry, so a command's own output can be placed between them. Pure: no React, unit-tested with `node --test`.
import type { ConsoleEntry } from "../../../types/api";

export type Block =
  | { kind: "prompt"; key: string; text: string; at: string }
  | { kind: "text"; key: string; text: string; at: string }
  | { kind: "live"; key: string; text: string }
  | { kind: "thinking"; key: string; text: string }
  | { kind: "question"; key: string; text: string; options: string[]; at: string }
  | { kind: "status"; key: string; text: string; at: string }
  | { kind: "done"; key: string; text: string; at: string }
  | { kind: "note"; key: string; text: string; at: string }
  | { kind: "error"; key: string; text: string; at: string };

/** The fold. `live`: a turn is running. */
export function fold(entries: ConsoleEntry[], live: boolean): Block[] {
  const blocks: Block[] = [];
  let streamed = "", streamedFrom = 0;
  const flush = () => {  // streamed text that no message has replaced yet (a stopped turn) stays visible
    if (streamed) blocks.push({ kind: "live", key: `${streamedFrom}`, text: streamed });
    streamed = "";
  };
  entries.forEach((entry, index) => {
    const key = `${index}`;
    switch (entry.role) {
      case "partial":
        if (!streamed) streamedFrom = index;
        streamed += entry.text;
        return;
      case "thinking":
        if (index === entries.length - 1 && live) blocks.push({ kind: "thinking", key, text: entry.text });
        return;
      case "claude":
        streamed = "";
        blocks.push({ kind: "text", key, text: entry.text, at: entry.at });
        return;
      case "you":
        flush();
        blocks.push({ kind: "prompt", key, text: entry.text, at: entry.at });
        return;
      case "status":
        streamed = "";
        blocks.push({ kind: "status", key, text: entry.text, at: entry.at });
        return;
      case "question":
        blocks.push({ kind: "question", key, text: entry.text, options: entry.options ?? [], at: entry.at });
        return;
      case "error":
        flush();
        blocks.push({ kind: "error", key, text: entry.text, at: entry.at });
        return;
      case "system":
        flush();
        blocks.push(entry.text === "Turn Finished." ? { kind: "done", key, text: "Done", at: entry.at }
          : { kind: "note", key, text: entry.text, at: entry.at });
        return;
    }
  });
  flush();
  const last = entries.at(-1);  // a turn ends with Done, a problem or a note: one ending on a step never finished
  if (!live && last?.role === "status")
    blocks.push({ kind: "note", key: `${entries.length}`, text: "This Step Did Not Finish. Send a Message to Carry On.", at: last.at });
  return blocks;
}

/** What Claude is doing now: the latest progress line of the running turn, if any. */
export function currentStatus(blocks: Block[]): string | null {
  for (let index = blocks.length - 1; index >= 0; index -= 1) {
    const block = blocks[index];
    if (block.kind === "status") return block.text;
    if (block.kind === "prompt" || block.kind === "text" || block.kind === "question") return null;
  }
  return null;
}
