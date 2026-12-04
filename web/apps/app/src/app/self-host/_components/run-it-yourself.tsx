import { Emblem } from "@magpie/ui";
import { siteMeta } from "@magpie/api-utils/site";

import { CopyCommand } from "./copy-command";

const INSTALL_COMMAND = "curl -fsSL https://openmagpie.ai | sh";

/** What a hosted deployment shows on every route, signed in or not: Magpie
 * collects with each person's own accounts, so it runs on their machine, not
 * ours. One column with the install command as the one bold element; the
 * command block is dark in both themes, like the sidebar. */
export function RunItYourself() {
  return (
    <main className="grid min-h-dvh place-items-center bg-canvas px-6 py-16">
      <div className="w-full max-w-xl">
        <p className="flex items-center gap-2 text-lg font-semibold text-foreground">
          <Emblem size={28} />
          OpenMagpie
        </p>

        <h1 className="mt-12 text-3xl font-semibold tracking-tight text-foreground sm:text-4xl">
          Run OpenMagpie yourself
        </h1>
        <p className="mt-4 text-base leading-relaxed text-muted">
          {siteMeta.pitch.lead} {siteMeta.pitch.follow}
        </p>

        <div className="mt-10">
          <CopyCommand command={INSTALL_COMMAND} />
        </div>

        <a
          href={siteMeta.repoUrl}
          className="mt-10 inline-block text-sm font-medium text-foreground underline underline-offset-4 hover:text-muted"
        >
          Setup guide and source on GitHub
        </a>
      </div>
    </main>
  );
}
