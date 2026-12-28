import { ConsoleLabel } from "./console-label";
import { Section, Heading } from "./section";

// Mirrors the README's sources table: keep the two in step.
const lanes = [
  {
    tag: "Today",
    live: true,
    title: "Public discussion",
    body: "Reddit, Hacker News, X, YouTube, Product Hunt, and any RSS or Atom feed: news, blogs, and forums that publish one.",
    sources: ["Reddit", "Hacker News", "X", "YouTube", "Product Hunt", "RSS / Atom"],
  },
  {
    tag: "Next",
    live: false,
    title: "More social networks",
    body: "Facebook, TikTok, and Instagram.",
    sources: ["Facebook", "TikTok", "Instagram"],
  },
  {
    tag: "Planned",
    live: false,
    title: "Communities you're in",
    body: "Slack workspaces and LinkedIn groups you already belong to. No admin or app install required.",
    sources: ["Slack", "LinkedIn"],
  },
];

export function WhereItListens({ band }: { band?: boolean }) {
  return (
    <Section id="where" band={band}>
      <ConsoleLabel>Where it listens</ConsoleLabel>
      <Heading className="max-w-2xl">
        Wherever communities are having the conversation.
      </Heading>

      <div className="mt-14 grid gap-12 lg:grid-cols-3 lg:gap-0 lg:divide-x lg:divide-ink/10 lg:dark:divide-paper/10">
        {lanes.map((l) => (
          <div key={l.title} className="reveal lg:px-10 lg:first:pl-0 lg:last:pr-0">
            <div className="flex items-center gap-2.5">
              <span
                aria-hidden
                className={
                  l.live
                    ? "pulse-dot size-2 rounded-full bg-signal"
                    : "size-2 rounded-full border border-ink/30 dark:border-paper/30"
                }
              />
              <span className="font-mono text-xs uppercase tracking-[0.22em] text-signal">
                {l.tag}
              </span>
            </div>
            <h3 className="mt-4 text-xl font-semibold">{l.title}</h3>
            <p className="mt-2 leading-relaxed text-ink-muted dark:text-paper/70">
              {l.body}
            </p>
            <ul className="mt-5 flex flex-wrap gap-2">
              {l.sources.map((src) => (
                <li
                  key={src}
                  className="rounded-full border border-ink/10 px-3 py-1 font-mono text-xs text-ink-muted dark:border-paper/10 dark:text-paper/70"
                >
                  {src}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </Section>
  );
}
