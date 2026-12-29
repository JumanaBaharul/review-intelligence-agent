import { useState } from "react";
import {
  BarChart,
  LabelList,
  Bar,
  XAxis,
  YAxis,
  ResponsiveContainer,
  Tooltip,
} from "recharts";
import { ArrowUpRight } from "lucide-react";
import { signs, type Insights, type Sign } from "./api";
import { Tag } from "./detail";
function suggestions(lines: string[]) {
  const seen = new Set<string>();
  return [...new Set(lines)]
    .filter((line) => {
      const topic =
        /\bpric(?:e|ing)\b/i.test(line) && /\bvalue\b/i.test(line)
          ? "pricing and value"
          : line;
      if (seen.has(topic)) return false;
      seen.add(topic);
      return true;
    })
    .slice(0, 2);
}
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
          <h2>
            {stats.total} {stats.total === 1 ? "review" : "reviews"}
          </h2>
          {prev && (
            <small>
              Previous period · {prev.total}{" "}
              {prev.total === 1 ? "review" : "reviews"}
            </small>
          )}
        </div>
        <div className="metrics">
          {signs.map((sign) => (
            <button key={sign} onClick={() => open("", sign)}>
              <Tag sign={sign} />
              <b>{stats.counts[sign] ?? 0}</b>
              <small>
                {Math.round((100 * (stats.counts[sign] ?? 0)) / stats.total)}%
                of {stats.total === 1 ? "1 review" : "reviews"}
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
            Show {share ? "counts" : "percentages"}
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
            margin={{ right: 54 }}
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
            >
              <LabelList
                dataKey="value"
                position="right"
                fill="#334155"
                formatter={(value) => String(value) + (share ? "%" : "")}
              />
            </Bar>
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
                  <th key={s}>
                    <Tag sign={s} />
                  </th>
                ))}
                <th>Recurring praise or complaints</th>
              </tr>
            </thead>
            <tbody>
              {stats.attributes.map((g) => (
                <tr key={g.id}>
                  <td>{g.label}</td>
                  <td>
                    <button onClick={() => open(g.id)}>
                      {g.mentions} (
                      {Math.round((100 * g.mentions) / stats.total)}%)
                    </button>
                  </td>
                  {signs.map((s) => (
                    <td key={s}>
                      {g.counts[s] ? (
                        <button
                          className={s}
                          aria-label={g.label + " " + s}
                          onClick={() => open(g.id, s)}
                        >
                          {g.counts[s]}
                        </button>
                      ) : (
                        <span className="zero">0</span>
                      )}
                    </td>
                  ))}
                  <td>
                    {g.recurring.length ? (
                      <div className="line">
                        {g.recurring.map((sign) => (
                          <Tag key={sign} sign={sign} />
                        ))}
                      </div>
                    ) : (
                      "—"
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <small>
          Mentions show the share of all reviews. Recurring praise or complaints
          require at least two positive or two negative reviews for that
          attribute.
        </small>
      </section>
      {stats.attributes
        .filter((g) => g.recurring.includes("Negative"))
        .map((g) => (
          <section className="panel" key={g.id}>
            <div className="row">
              <h3>{g.label} · recurring complaint</h3>
              <button onClick={() => open(g.id, "Negative")}>
                View reviews <ArrowUpRight size={16} />
              </button>
            </div>
            <ul className="suggestions">
              {suggestions(g.suggestions).map((x) => (
                <li key={x}>{x}</li>
              ))}
            </ul>
          </section>
        ))}
    </>
  );
}
