import type { SourceWire } from "@magpie/schema";
import { RelativeTime } from "@magpie/ui";

/** Where a feed polls: each source's label, kind, newest event and tags. */
export function FeedSources({ feedId, sources }: { feedId: string; sources: SourceWire[] }) {
  return (
    <section aria-labelledby="feed-sources" className="rounded-lg bg-surface shadow">
      <h2 id="feed-sources" className="border-b border-hairline px-4 py-3 text-sm font-semibold text-foreground">
        Sources <span className="font-normal text-muted">{sources.length}</span>
      </h2>
      {sources.length === 0 ? (
        <p className="px-4 py-6 text-sm text-muted">
          No sources yet. Add them with{" "}
          <code className="font-mono text-foreground">magpie feed source set --feed {feedId}</code>.
        </p>
      ) : (
        <ul className="divide-y divide-hairline">
          {sources.map((source) => (
            <li key={source.id} className="min-w-0 px-4 py-3">
              <p className="font-medium text-foreground [overflow-wrap:anywhere]">{source.display}</p>
              <p className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted">
                <span>{source.spec.kind}</span>
                <span aria-hidden>|</span>
                <span>
                  {source.last_event_at ? (
                    <>
                      Newest event <RelativeTime iso={source.last_event_at} />
                    </>
                  ) : (
                    "No events yet"
                  )}
                </span>
                {Object.entries(source.meta ?? {}).map(([key, value]) => (
                  <span key={key} className="rounded bg-wash px-1.5 py-0.5 text-faint">
                    {key}: {value}
                  </span>
                ))}
              </p>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
