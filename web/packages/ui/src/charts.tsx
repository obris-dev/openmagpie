"use client";

// Charts on Recharts, behind their own entry (`@magpie/ui/charts`) so nothing
// that imports `@magpie/ui` pulls the library in. Every chart takes its
// colors from the theme's tokens (dark mode comes with them) and its words
// from the caller (DESIGN.md, "Charts").

import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { formatCompactCount } from "./number-format";

/** What a bar chart shows for one point: its bar's height, its tick under
 * it, and the words its tooltip (and the table a screen reader gets) say. */
export type BarDatum = { key: string; value: number; tick: string; words: string };

const TICK = { fontSize: 12, fill: "var(--role-muted)" };

/** One series of bars over time, in our look: a light horizontal grid, muted
 * 12px ticks (counts compact, "1.2K"), no animation, a tooltip of the
 * caller's words in a hairline box (6px radius, no shadow), and the same
 * words as a table for a screen reader. The drawing is hidden from a screen
 * reader and takes no keyboard focus (Recharts' keyboard layer is off): the
 * table says it. `color` is a CSS color, a theme token (`var(--role-…)`). */
export function BarSeries({
  data,
  color,
  label,
  height = 160,
}: {
  data: readonly BarDatum[];
  color: string;
  /** What the chart is ("Delivered per day"): its table's caption, for a
   * screen reader (the caller shows it, hidden from one). */
  label: string;
  height?: number;
}) {
  return (
    <figure className="m-0">
      <div aria-hidden style={{ height }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={[...data]}
            margin={{ top: 4, right: 0, bottom: 0, left: 0 }}
            barCategoryGap="20%"
            accessibilityLayer={false}
          >
            <CartesianGrid vertical={false} stroke="var(--role-hairline)" />
            <XAxis
              dataKey="tick"
              tickLine={false}
              axisLine={false}
              interval="preserveStartEnd"
              minTickGap={24}
              tick={TICK}
            />
            <YAxis
              allowDecimals={false}
              tickLine={false}
              axisLine={false}
              width={44}
              tick={TICK}
              tickFormatter={(value: number) => formatCompactCount(value)}
            />
            <Tooltip
              isAnimationActive={false}
              cursor={{ fill: "color-mix(in oklab, var(--role-wash) 60%, transparent)" }}
              content={({ active, payload }) => {
                const datum = active ? (payload?.[0]?.payload as BarDatum | undefined) : undefined;
                return datum ? (
                  <div className="rounded-sm border border-hairline bg-surface px-2.5 py-1.5 text-xs text-foreground">
                    {datum.words}
                  </div>
                ) : null;
              }}
            />
            <Bar dataKey="value" fill={color} radius={[2, 2, 0, 0]} isAnimationActive={false} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <table className="sr-only">
        <caption>{label}</caption>
        <tbody>
          {data.map((datum) => (
            <tr key={datum.key}>
              <td>{datum.words}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}
