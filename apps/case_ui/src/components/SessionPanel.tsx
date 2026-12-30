import { Button } from "./ui";

interface SessionPanelProps {
  analyst: string;
  token: string;
  loading: boolean;
  connected: boolean;
  onAnalystChange: (value: string) => void;
  onTokenChange: (value: string) => void;
  onConnect: () => void;
  onSignOut: () => void;
}

export function SessionPanel(props: SessionPanelProps) {
  if (props.connected) {
    return <section className="session-card"><p className="eyebrow">Protected session</p><h2>{props.analyst}</h2><p className="muted">Connected to the protected pilot queue.</p><Button variant="secondary" type="button" onClick={props.onSignOut}>Sign out</Button></section>;
  }
  return (
    <section className="session-card">
      <p className="eyebrow">Protected session</p>
      <h2>Connect to your queue</h2>
      <label className="field-label" htmlFor="analyst-id">Analyst ID</label>
      <input id="analyst-id" className="field-input" autoComplete="username" value={props.analyst} onChange={(event) => props.onAnalystChange(event.target.value)} placeholder="maker" />
      <label className="field-label" htmlFor="bearer-token">Bearer token</label>
      <input id="bearer-token" className="field-input" type="password" autoComplete="current-password" value={props.token} onChange={(event) => props.onTokenChange(event.target.value)} placeholder="Paste pilot token" />
      <Button type="button" onClick={props.onConnect} disabled={props.loading}>{props.loading ? "Connecting…" : "Connect"}</Button>
      <p className="helper">Synthetic pilot data only. AI-generated conclusions remain advisory.</p>
    </section>
  );
}
