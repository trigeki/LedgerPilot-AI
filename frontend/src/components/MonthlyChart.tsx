import { formatCents } from "@/lib/format";

type Point = { month: string; revenue_cents: number; expenses_cents: number };

export function MonthlyChart({ data }: { data: Point[] }) {
  if (data.length === 0) return <p className="text-sm text-slate-600">No posted transactions yet.</p>;
  const max = Math.max(1, ...data.flatMap((d) => [d.revenue_cents, d.expenses_cents]));
  const width = 560;
  const height = 200;
  const group = width / data.length;
  const bar = Math.min(36, group / 3);
  return (
    <figure>
      <svg viewBox={`0 0 ${width} ${height + 24}`} className="h-auto w-full" role="img" aria-labelledby="monthly-title">
        <title id="monthly-title">Monthly revenue and expenses (posted transactions)</title>
        <line x1="0" y1={height} x2={width} y2={height} stroke="#cbd5e1" />
        {data.map((d, i) => {
          const x = i * group + group / 2;
          const rh = (Math.max(0, d.revenue_cents) / max) * (height - 10);
          const eh = (Math.max(0, d.expenses_cents) / max) * (height - 10);
          return (
            <g key={d.month}>
              <rect x={x - bar - 2} y={height - rh} width={bar} height={rh} rx="3" fill="#047857" />
              <rect x={x + 2} y={height - eh} width={bar} height={eh} rx="3" fill="#b91c1c" />
              <text x={x} y={height + 16} textAnchor="middle" fontSize="12" fill="#475569">
                {d.month}
              </text>
            </g>
          );
        })}
      </svg>
      <figcaption className="mt-2 flex gap-4 text-xs text-slate-700">
        <span className="flex items-center gap-1">
          <span aria-hidden="true" className="inline-block h-3 w-3 rounded-sm bg-emerald-700" /> Revenue
        </span>
        <span className="flex items-center gap-1">
          <span aria-hidden="true" className="inline-block h-3 w-3 rounded-sm bg-red-700" /> Expenses
        </span>
      </figcaption>
      <table className="sr-only">
        <caption>Monthly revenue and expenses</caption>
        <thead>
          <tr>
            <th scope="col">Month</th>
            <th scope="col">Revenue</th>
            <th scope="col">Expenses</th>
          </tr>
        </thead>
        <tbody>
          {data.map((d) => (
            <tr key={d.month}>
              <th scope="row">{d.month}</th>
              <td>{formatCents(d.revenue_cents)}</td>
              <td>{formatCents(d.expenses_cents)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}
