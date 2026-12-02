import { useEffect, useRef, useState } from "react";
import { GlassButton } from "@zakisheriff/liquid-glass";
import { startSwarm } from "./swarm.js";

const REPO = "https://github.com/zakisheriff/Jovent-Swarm";
const PROMPT = `Install the Jovent Swarm skill from ${REPO} and find me jobs.`;

const CopyIcon = () => (
  <svg viewBox="0 0 16 16" shapeRendering="crispEdges" fill="currentColor" width="16" height="16" aria-hidden="true">
    <path d="M5 1h9v10h-2V3H5zM2 4h9v11H2zm2 2v7h5V6z" />
  </svg>
);
const GitHubIcon = () => (
  <svg viewBox="0 0 16 16" fill="currentColor" width="18" height="18" aria-hidden="true">
    <path d="M8 0a8 8 0 0 0-2.53 15.59c.4.07.55-.17.55-.38v-1.33c-2.23.48-2.7-1.07-2.7-1.07-.36-.92-.89-1.17-.89-1.17-.73-.5.06-.49.06-.49.8.06 1.23.83 1.23.83.72 1.22 1.87.87 2.33.66.07-.52.28-.87.5-1.07-1.78-.2-3.65-.89-3.65-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82a7.6 7.6 0 0 1 4 0c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.28.82 2.15 0 3.07-1.87 3.75-3.66 3.95.29.25.54.74.54 1.49v2.2c0 .21.15.46.55.38A8 8 0 0 0 8 0Z" />
  </svg>
);

export default function App() {
  const canvasRef = useRef(null);
  const heroRef = useRef(null);
  const [copied, setCopied] = useState(false);
  const [fed, setFed] = useState(false);
  const [full, setFull] = useState(false);

  useEffect(() => {
    let t;
    const stop = startSwarm(canvasRef.current, heroRef.current, () => {
      setFed(true);
      clearTimeout(t);
      t = setTimeout(() => setFed(false), 380);
    });
    const onPointerDown = (e) => {
      if (!e.target.closest?.(".jovent")) setFull(false);
      const sel = window.getSelection();
      if (!sel || sel.isCollapsed) return;
      const anchor = sel.anchorNode?.nodeType === 3 ? sel.anchorNode.parentElement : sel.anchorNode;
      if (!anchor || !anchor.contains?.(e.target)) {
        sel.removeAllRanges();
      }
    };
    window.addEventListener("pointerdown", onPointerDown);
    return () => {
      stop();
      clearTimeout(t);
      window.removeEventListener("pointerdown", onPointerDown);
    };
  }, []);

  async function copy() {
    try {
      await navigator.clipboard.writeText(PROMPT);
    } catch {
      const ta = Object.assign(document.createElement("textarea"), { value: PROMPT });
      document.body.append(ta); ta.select(); document.execCommand("copy"); ta.remove();
    }
    setCopied(true);
    setTimeout(() => setCopied(false), 2200);
  }

  return (
    <>
      <canvas id="swarm" ref={canvasRef} aria-hidden="true" />
      <main className={`hero${fed ? " fed" : ""}`} ref={heroRef}>
        <div className="title" onMouseLeave={() => setFull(false)}>
        <h1 className={full ? "expanded" : ""}>
          <button
            type="button"
            className="jovent"
            onMouseEnter={() => setFull(true)}
            onFocus={() => setFull(true)}
            onBlur={() => setFull(false)}
            onClick={() => setFull(true)}
            aria-expanded={full}
            aria-label="Jovent: Job Venture Agent"
          >
            Jo<span className="grow g1">b </span>Ve<span className="grow g2">nture Age</span>nt
          </button>{" "}
          Swarm
        </h1>
        </div>
        <p className="prompt">
          Install the <b>Jovent Swarm</b> skill from {REPO} and find me jobs.
        </p>

        <div className="actions">
          <GlassButton variant="filled" tint="#f6c445" size="sm" icon={<CopyIcon />} onClick={copy} className="copy">
            {copied ? "Copied, paste it in your agent" : "Copy agent prompt"}
          </GlassButton>
          <GlassButton variant="glass" size="sm" icon={<GitHubIcon />} href={REPO} target="_blank" rel="noopener noreferrer" aria-label="GitHub repository" title="GitHub" />
        </div>

        <p className="agents"><span className="agents-best">Works best with Antigravity</span> · Claude Code · Codex · Cursor</p>
      </main>
    </>
  );
}
