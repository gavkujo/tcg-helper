/** Agent — Phase 5 makes this real (tool-using LLM). Phase 1 is a thin
 *  one-shot prompt round-trip so we can prove the pipe is open. */
import { useState } from "react";
import { api } from "../api";

interface Msg {
  role: "user" | "agent";
  text: string;
}

export default function Agent() {
  const [messages, setMessages] = useState<Msg[]>([
    {
      role: "agent",
      text:
        "Phase 1 echo. I'm a one-shot prompt against your local Qwen 2.5 7B " +
        "right now — no tools, no memory of your data yet. Phase 5 wires me " +
        "into the ledger, wiki, and pricing engine.",
    },
  ]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);

  async function send() {
    const prompt = input.trim();
    if (!prompt || busy) return;
    setMessages((m) => [...m, { role: "user", text: prompt }]);
    setInput("");
    setBusy(true);
    try {
      const r = await api.llmEcho(prompt);
      setMessages((m) => [
        ...m,
        {
          role: "agent",
          text: r.ok ? r.response ?? "(empty response)" : `error: ${r.error}`,
        },
      ]);
    } catch (e) {
      setMessages((m) => [
        ...m,
        { role: "agent", text: `error: ${(e as Error).message}` },
      ]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="chat">
      <div className="chat-log">
        {messages.map((m, i) => (
          <div key={i} className={`chat-msg ${m.role}`}>
            {m.text}
          </div>
        ))}
        {busy && <div className="chat-msg agent dim">thinking…</div>}
      </div>
      <form
        className="chat-input-row"
        onSubmit={(e) => {
          e.preventDefault();
          send();
        }}
      >
        <input
          autoFocus
          placeholder="Ask the agent anything (Phase 1: echo only)"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          disabled={busy}
        />
        <button type="submit" className="primary" disabled={busy || !input.trim()}>
          Send
        </button>
      </form>
    </div>
  );
}
