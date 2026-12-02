// node --test (TypeScript type stripping, no dependency): the console's pure logic.
import { test } from "node:test";
import assert from "node:assert/strict";
import type { ConsoleEntry } from "../../../types/api";
import { currentStatus, fold } from "./fold.ts";
import { AT_DRAFT, promptHistory, search, step } from "./history.ts";
import { commandList, matchCommands, parseCommand } from "./commands.ts";
import { keyAction, type KeyContext } from "./keys.ts";

const at = "2026-11-27T10:00:00";
const e = (role: ConsoleEntry["role"], text: string, more: Partial<ConsoleEntry> = {}): ConsoleEntry => ({ at, role, text, ...more });

test("a turn reads as messages, plain progress lines and Done", () => {
  const blocks = fold([
    e("you", "Make the video."),
    e("partial", "Start"), e("partial", "ing"),
    e("status", "Writing the script…"),
    e("claude", "The script is ready for you."),
    e("system", "Turn Finished."),
  ], false);
  assert.deepEqual(blocks.map((block) => [block.kind, "text" in block ? block.text : ""]), [
    ["prompt", "Make the video."], ["status", "Writing the script…"], ["text", "The script is ready for you."], ["done", "Done"],
  ]);  // streamed text replaced by the step and the message
});

test("the working line shows the current step until Claude speaks", () => {
  assert.equal(currentStatus(fold([e("you", "go"), e("status", "Rendering a preview…")], true)), "Rendering a preview…");
  assert.equal(currentStatus(fold([e("you", "go"), e("status", "Rendering a preview…"), e("claude", "Done.")], true)), null);
  assert.equal(currentStatus(fold([e("you", "go")], true)), null);
});

test("a step that never finished says so plainly; streamed text without a message stays; thinking only while latest", () => {
  const cut = fold([e("you", "go"), e("status", "Building the scenes…")], false);
  assert.equal(cut.at(-1)?.kind, "note");
  assert.deepEqual(fold([e("you", "a"), e("partial", "half a sen")], false).map((block) => block.kind), ["prompt", "live"]);
  assert.equal(fold([e("thinking", "Thinking…")], true)[0].kind, "thinking");
  assert.equal(fold([e("thinking", "Thinking…"), e("claude", "x")], true).length, 1);
});

test("history walks back through prompts and returns the draft", () => {
  const history = promptHistory([e("you", "one"), e("claude", "x"), e("you", "two"), e("you", "two")]);
  assert.deepEqual(history, ["one", "two"]);
  const back = step(history, AT_DRAFT, -1, "draft")!;
  assert.equal(back.text, "two");
  const further = step(history, back.at, -1, "two")!;
  assert.equal(further.text, "one");
  assert.equal(step(history, further.at, -1, "one"), null);
  const forward = step(history, step(history, further.at, 1, "one")!.at, 1, "two")!;
  assert.equal(forward.text, "draft");
  assert.deepEqual(search(["make it blue", "shorter", "blue again"], "blue"), ["blue again", "make it blue"]);
});

test("the console's own commands: help, clear and stop; everything else is a message", () => {
  assert.deepEqual(commandList().map((command) => command.name), ["help", "clear", "stop"]);
  assert.deepEqual(matchCommands(commandList(), "c").map((command) => command.name), ["clear"]);
  assert.deepEqual(parseCommand("/clear"), { name: "clear", args: "" });
  assert.equal(parseCommand("not a command"), null);
});

test("keys: Enter sends, Shift/Alt+Enter and Ctrl+J add a line, Esc stops; no mode or detail keys", () => {
  const idle: KeyContext = { menuOpen: false, busy: false, empty: false, onFirstLine: true, onLastLine: true, selecting: false };
  assert.equal(keyAction({ key: "Enter" }, idle), "submit");
  assert.equal(keyAction({ key: "Enter", shift: true }, idle), "newline");
  assert.equal(keyAction({ key: "Enter", alt: true }, idle), "newline");
  assert.equal(keyAction({ key: "j", ctrl: true }, idle), "newline");
  assert.equal(keyAction({ key: "Enter" }, { ...idle, menuOpen: true }), "menu-accept");
  assert.equal(keyAction({ key: "Escape" }, { ...idle, busy: true }), "stop");
  assert.equal(keyAction({ key: "Tab", shift: true }, idle), "none");  // no modes to cycle
  assert.equal(keyAction({ key: "o", ctrl: true }, idle), "none");  // no tool output to expand
  assert.equal(keyAction({ key: "ArrowUp" }, idle), "history-older");
  assert.equal(keyAction({ key: "c", ctrl: true }, { ...idle, busy: true }), "stop");
  assert.equal(keyAction({ key: "c", ctrl: true }, { ...idle, selecting: true }), "none");  // copy stays copy
  assert.equal(keyAction({ key: "?" }, { ...idle, empty: true }), "toggle-help");
  assert.equal(keyAction({ key: "r", ctrl: true }, idle), "search-history");
});
