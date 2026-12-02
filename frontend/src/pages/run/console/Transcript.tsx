// The console's conversation: "›" for your messages, ⏺ for what Claude says, a quiet line for each step of the work
// ("Writing the script…"), a ✓ when a turn is done and a plain sentence when something went wrong.
import type { ReactNode } from "react";
import { Markdown } from "../../../components/ui/Markdown";
import type { Block } from "./fold";

export interface LocalBlock { kind: "local"; key: string; title: string; body: ReactNode }  // a command's output, kept on this page only

function Entry({ block, onOption }: { block: Block | LocalBlock; onOption: (text: string) => void }) {
  switch (block.kind) {
    case "prompt":
      return <li className="con__prompt"><span className="con__glyph" aria-hidden="true">›</span><span className="sr-only">You: </span><span className="con__text">{block.text}</span></li>;
    case "text":
      return <li className="con__said"><span className="con__glyph" aria-hidden="true">⏺</span><span className="sr-only">Claude: </span><div className="con__md"><Markdown text={block.text} compact /></div></li>;
    case "live":
      return <li className="con__said con__said--live" aria-hidden="true"><span className="con__glyph">⏺</span><div className="con__md"><Markdown text={block.text} compact /></div></li>;
    case "thinking":
      return <li className="con__thinking" aria-hidden="true"><span className="con__glyph">✻</span>{block.text}</li>;
    case "status":
      return <li className="con__step"><span className="con__glyph" aria-hidden="true">·</span><span className="con__quiet">{block.text}</span></li>;
    case "question":
      return (
        <li className="con__said">
          <span className="con__glyph" aria-hidden="true">?</span><span className="sr-only">Claude asks: </span>
          <div className="con__md"><Markdown text={block.text} compact />
            {block.options.length ? <div className="con__options">{block.options.map((option, index) => (
              <button key={option} type="button" className="con__option" onClick={() => onOption(option)}>{index + 1}. {option}</button>
            ))}</div> : null}
          </div>
        </li>
      );
    case "error":
      return <li className="con__error"><span className="con__glyph" aria-hidden="true">!</span><span className="sr-only">Problem: </span>{block.text}</li>;
    case "done":
      return <li className="con__summary"><span className="con__glyph" aria-hidden="true">✓</span>{block.text}</li>;
    case "note":
      return <li className="con__divider"><span>{block.text}</span></li>;
    case "local":  // a command run here: its line as typed, then its output
      return <li className="con__local"><div className="con__echo">{block.title}</div><div className="con__local-body">{block.body}</div></li>;
  }
}

/** Blocks and command output merged by position (a block's key is the index of its first entry). */
export function Transcript({ blocks, local, streamed, onOption, empty }: {
  blocks: Block[]; local: (LocalBlock & { after: number })[]; streamed: string; onOption: (text: string) => void; empty: ReactNode;
}) {
  const all: { order: number; block: Block | LocalBlock }[] = [
    ...blocks.map((block) => ({ order: Number(block.key), block })),
    ...local.map((block) => ({ order: block.after - 0.5, block })),
  ].sort((a, b) => a.order - b.order);
  return (
    <ol className="con__log" aria-label="Conversation with Claude" aria-live="polite" aria-relevant="additions">
      {all.length || streamed ? all.map(({ block }) => <Entry key={block.key} block={block} onOption={onOption} />)
        : <li className="con__empty">{empty}</li>}
      {streamed ? <Entry block={{ kind: "live", key: "streaming", text: streamed }} onOption={onOption} /> : null}
    </ol>
  );
}
