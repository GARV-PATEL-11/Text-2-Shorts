// The console's own commands. Everything technical (model, mode, tools, permissions) is Faraday's: the console only
// starts a new conversation, stops Claude, or shows these. Pure; unit-tested.

export interface Command { name: string; args?: string; description: string; kind: "local" }

export const LOCAL: Command[] = [
  { name: "help", description: "What You Can Type and Press", kind: "local" },
  { name: "clear", description: "Start a New Conversation", kind: "local" },
  { name: "stop", description: "Stop Claude (Esc)", kind: "local" },
];

export function commandList(): Command[] {
  return LOCAL;
}

/** Commands matching what follows the "/": names starting with it first, then names containing it. */
export function matchCommands(commands: Command[], typed: string): Command[] {
  const wanted = typed.toLowerCase();
  const starts = commands.filter((command) => command.name.toLowerCase().startsWith(wanted));
  return [...starts, ...commands.filter((command) => !starts.includes(command) && command.name.toLowerCase().includes(wanted))];
}

/** "/clear" → { name: "clear", args: "" }; null when the text is not a command. */
export function parseCommand(text: string): { name: string; args: string } | null {
  const found = text.trim().match(/^\/([\w:.-]+)(?:\s+([\s\S]*))?$/);
  return found ? { name: found[1], args: (found[2] ?? "").trim() } : null;
}
