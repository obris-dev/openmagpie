import { useEffect, useRef, useState } from "react";

/** How a list's rows open a run's drawer in place: a row's link, and opening
 * it with what the row already shows. */
export type RowOpener<Row> = { href: (runId: string) => string; open: (row: Row, href: string) => void };

/** A run's drawer open while the URL names it (`?run=`), on a page that lists
 * runs (a step's, Activity). A row opens it in place and hands over what it
 * already shows (`seed`), so the drawer starts full; closing goes Back when
 * this page opened it (Back would have closed it anyway), else drops `run`
 * from the current entry (a copied link has nothing to go back to, and Back
 * must not reopen it). `hrefOf` is the page's URL with a run open, or none
 * (null). */
export function useRunInUrl<Row extends { run: { id: string } }>(
  runId: string | null,
  hrefOf: (runId: string | null) => string,
) {
  const [seeds, setSeeds] = useState<Map<string, Row>>(() => new Map());
  const openedHere = useRef(false);
  useEffect(() => {
    if (runId === null) openedHere.current = false;
  }, [runId]);

  const opener: RowOpener<Row> = {
    href: (id) => hrefOf(id),
    open: (row, href) => {
      setSeeds((had) => new Map(had).set(row.run.id, row));
      openedHere.current = true;
      window.history.pushState(null, "", href);
    },
  };
  function close() {
    if (openedHere.current) {
      openedHere.current = false;
      window.history.back();
      return;
    }
    window.history.replaceState(null, "", hrefOf(null));
  }

  return { seed: runId ? (seeds.get(runId) ?? null) : null, opener, close };
}
