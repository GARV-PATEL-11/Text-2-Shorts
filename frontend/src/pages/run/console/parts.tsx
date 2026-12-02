// The console's footer hint and shortcut help. Faraday runs everything in Auto mode: no modes, models or permission
// prompts to choose here; the user decides at the checkpoints.

export function Footer({ busy, empty, onHelp }: { busy: boolean; empty: boolean; onHelp: () => void }) {
  return (
    <div className="con__status" id="console-hints">
      <span className="con__quiet con__keyhint">{busy ? "Esc to Stop" : empty ? "" : "Enter to Send · Shift+Enter for a New Line"}</span>
      <button type="button" className="con__help-button" onClick={onHelp} title="Shortcuts (?)">? for Shortcuts</button>
    </div>
  );
}

const SHORTCUTS: [string, [string, string][]][] = [
  ["Send", [["Enter", "Send; While Claude Works, Queue It"], ["Shift+Enter, Alt+Enter, Ctrl+J", "A New Line"]]],
  ["Stop", [["Esc", "Stop Claude; Esc Again Returns Queued Messages"], ["Esc Esc", "Clear the Message"]]],
  ["Earlier Messages", [["↑ ↓", "Earlier Messages"], ["Ctrl+R", "Search Them"]]],
  ["Commands", [["/clear", "Start a New Conversation"], ["/stop", "Stop Claude"], ["?", "These Shortcuts"]]],
];

export function ShortcutHelp() {
  return (
    <div className="con__help" aria-label="Keyboard Shortcuts" role="region">
      {SHORTCUTS.map(([group, keys]) => (
        <dl key={group}><div className="con__help-group">{group}</div>
          {keys.map(([key, what]) => <div key={key}><dt>{key}</dt><dd>{what}</dd></div>)}
        </dl>
      ))}
    </div>
  );
}
