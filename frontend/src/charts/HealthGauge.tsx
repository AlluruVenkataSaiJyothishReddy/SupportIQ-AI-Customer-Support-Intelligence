import type { Health } from "../api/types";
import { NO_DATA, percent } from "../format";

const PARTS: Record<string, string> = {
  satisfaction: "Good ratings",
  sentiment: "Not negative",
  no_escalation: "Not escalated",
};

export function healthLevel(score: number) {
  if (score >= 700) return { label: "Good", color: "var(--color-violet)" };
  if (score >= 500) return { label: "Needs attention", color: "var(--color-warning)" };
  return { label: "At risk", color: "var(--color-critical)" };
}

const RADIUS = 70;
const LENGTH = Math.PI * RADIUS;
const ARC = `M 20 90 A ${RADIUS} ${RADIUS} 0 0 1 160 90`;

export function HealthGauge({ health }: { health: Health }) {
  const { score } = health;
  const level = score === null ? null : healthLevel(score);
  return (
    <div className="flex flex-1 flex-col items-center">
      <div
        role="meter"
        aria-label="Customer health score"
        aria-valuemin={0}
        aria-valuemax={1000}
        aria-valuenow={score ?? 0}
        aria-valuetext={level ? `${score} of 1000, ${level.label}` : "Not enough data"}
        className="relative w-full max-w-52"
      >
        <svg viewBox="0 0 180 112" aria-hidden className="w-full">
          <path d={ARC} fill="none" stroke="var(--color-raised)" strokeWidth="13" strokeLinecap="round" />
          {score !== null && score > 0 && level && (
            <path
              d={ARC}
              fill="none"
              stroke={level.color}
              strokeWidth="13"
              strokeLinecap="round"
              strokeDasharray={`${(LENGTH * score) / 1000} ${LENGTH}`}
            />
          )}
          <text x="20" y="110" textAnchor="middle" fontSize="10" fill="var(--color-ink-3)">
            0
          </text>
          <text x="160" y="110" textAnchor="middle" fontSize="10" fill="var(--color-ink-3)">
            1,000
          </text>
        </svg>
        <div className="absolute inset-x-0 bottom-4 text-center">
          <p className="font-semibold text-3xl leading-tight">{score ?? NO_DATA}</p>
          <p className="text-ink-2 text-xs">{level?.label ?? "Not enough data"}</p>
        </div>
      </div>
      <dl className="mt-3 w-full space-y-1.5 text-sm">
        {Object.entries(health.parts).map(([key, value]) => (
          <div key={key} className="flex justify-between gap-2">
            <dt className="text-ink-2">
              {PARTS[key] ?? key}{" "}
              <span className="text-ink-3 text-xs">
                ({Math.round((health.weights[key] ?? 0) * 100)}% of score)
              </span>
            </dt>
            <dd className="tabular-nums">{percent(value)}</dd>
          </div>
        ))}
        <div className="flex justify-between gap-2 border-line border-t pt-2">
          <dt className="text-ink-2" title="Open tickets that are negative, urgent or escalated">
            Escalation risk
          </dt>
          <dd className="tabular-nums">
            {health.at_risk} of {health.open_tickets} open
          </dd>
        </div>
      </dl>
    </div>
  );
}
