import { useState } from "react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  ResponsiveContainer,
  Tooltip,
} from "recharts";
import { ArrowUpRight } from "lucide-react";
import { signs, type Insights, type Sign } from "./api";
import { Tag } from "./detail";
export default function Charts({
  stats,
  open,
}: {
  stats: Insights;
  open: (id: string, sign?: Sign) => void;
}) {
  const [share, toggle] = useState(false);
  const prev = stats.previous;
  return (
    <>
      <section className="panel">
        <div className="row">
          <h2>{stats.total} reviews</h2>
          {prev && <small>Previous period · {prev.total} reviews</small>}
        </div>
        <div className="metrics">
          {signs.map((sign) => (
            <button key={sign} onClick={() => open("", sign)}>
              <Tag sign={sign} />
              <b>{stats.counts[sign] ?? 0}</b>
              <small>
                {Math.round((100 * (stats.counts[sign] ?? 0)) / stats.total)}%
                of reviews
                {prev && prev.total > 0 && (
                  <span className="block">
                    Prior · {prev.counts[sign] ?? 0} / {prev.total}
                  </span>
                )}
              </small>
            </button>
          ))}
        </div>
      </section>
      <section className="panel">
        <div className="row">
          <h2>Most mentioned attributes</h2>
          <button onClick={() => toggle(!share)}>
            Show {share ? "volume" : "share"}
          </button>
        </div>
        <small>
          {share
            ? "Share of all reviews (%)"
            : "Reviews mentioning each attribute"}{" "}
          · Select a count to inspect the evidence
        </small>
        <ResponsiveContainer
          width="100%"
          height={stats.attributes.length * 44 + 48}
        >
          <BarChart
            layout="vertical"
            data={stats.attributes.map((g) => ({
              ...g,
              value: share
                ? Math.round((100 * g.mentions) / stats.total)
                : g.mentions,
            }))}
          >
            <XAxis type="number" allowDecimals={false} />
            <YAxis
              type="category"
              dataKey="label"
              width={116}
              tick={{ fontSize: 12 }}
            />
            <Bar
              dataKey="value"
              cursor="pointer"
              onClick={(_, index) => open(stats.attributes[index].id)}
              name={share ? "Share (%)" : "Mentions"}
              fill="#285eb9"
              barSize={16}
              radius={[0, 4, 4, 0]}
              isAnimationActive={false}
            />
            <Tooltip />
          </BarChart>
        </ResponsiveContainer>
        <div
          className="scroll"
          role="region"
          tabIndex={0}
          aria-label="Attribute evidence"
        >
          <table>
            <thead>
              <tr>
                <th>Attribute</th>
                <th>Mentions</th>
                {signs.map((s) => (
                  <th key={s}>{s}</th>
                ))}
                <th>Recurring</th>
              </tr>
            </thead>
            <tbody>
              {stats.attributes.map((g) => (
                <tr key={g.id}>
                  <td>{g.label}</td>
                  <td>
                    <button onClick={() => open(g.id)}>
                      {g.mentions} / {stats.total}
                    </button>
                  </td>
                  {signs.map((s) => (
                    <td key={s}>
                      <button
                        aria-label={g.label + " " + s}
                        disabled={!g.counts[s]}
                        onClick={() => open(g.id, s)}
                      >
                        {g.counts[s] ?? 0} / {g.mentions}
                      </button>
                    </td>
                  ))}
                  <td>{g.recurring.join(", ") || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <small>
          Recurring means at least two different reviews with the same sign.
          Mixed is counted separately.
        </small>
      </section>
      {stats.attributes
        .filter((g) => g.recurring.includes("Negative"))
        .map((g) => (
          <section className="panel" key={g.id}>
            <div className="row">
              <h3>{g.label} · recurring complaint</h3>
              <button onClick={() => open(g.id, "Negative")}>
                Verify <ArrowUpRight size={16} />
              </button>
            </div>
            {[...new Set(g.suggestions)].slice(0, 2).map((x) => (
              <p key={x}>{x}</p>
            ))}
          </section>
        ))}
    </>
  );
}
