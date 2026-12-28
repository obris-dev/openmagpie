import { INSTALL_COMMAND_PLACEMENT, Mascot } from "@magpie/ui";
import { siteMeta } from "@magpie/api-utils/site";
import { InstallBlock } from "./install-block";
import { LiveTicker } from "./live-ticker";
import { Container } from "./section";

const badges = ["Apache 2.0", "Self-hostable", "Bring your own LLM"];

export function Hero() {
  return (
    <section
      id="top"
      className="relative overflow-hidden border-b border-ink/10 dark:border-paper/10"
    >
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top,_rgba(0,183,195,0.10),_transparent_55%)] dark:bg-[radial-gradient(ellipse_at_top,_rgba(125,249,255,0.07),_transparent_50%)]"
      />
      {/* Signal-grid floor. */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 opacity-[0.35] [background-image:linear-gradient(rgba(0,183,195,0.07)_1px,transparent_1px),linear-gradient(90deg,rgba(0,183,195,0.07)_1px,transparent_1px)] [background-size:48px_48px] [mask-image:radial-gradient(ellipse_at_top,black,transparent_75%)]"
      />

      <Container className="relative z-10 pt-32 pb-16 sm:pt-40">
        <div className="load-in flex flex-wrap items-center gap-2">
          {badges.map((b) => (
            <span
              key={b}
              className="rounded-full border border-ink/10 bg-surface px-3 py-1 text-xs font-medium text-ink-muted dark:border-paper/10 dark:text-paper/70"
            >
              {b}
            </span>
          ))}
        </div>

        <h1
          className="load-in mt-7 max-w-4xl text-5xl font-bold tracking-tight text-balance sm:text-7xl"
          style={{ animationDelay: "80ms" }}
        >
          {siteMeta.pitch.lead}{" "}
          <span className="text-signal [text-shadow:0_0_22px_rgba(0,183,195,0.18)]">
            {siteMeta.pitch.follow}
          </span>
        </h1>

        <div className="mt-10 grid gap-10 lg:grid-cols-2 lg:gap-12">
          <div>
            <p
              className="load-in max-w-xl text-lg leading-relaxed text-ink-muted dark:text-paper/70"
              style={{ animationDelay: "160ms" }}
            >
              OpenMagpie is an open-source, self-hostable social listening tool.
              Describe what you care about in plain language, and it surfaces
              the posts worth your reply from the communities you follow, so you
              spend your time engaging, not searching.
            </p>
            <div
              className="load-in mt-8 max-w-lg"
              style={{ animationDelay: "240ms" }}
            >
              <InstallBlock placement={INSTALL_COMMAND_PLACEMENT.HERO} />
            </div>
          </div>

          <div className="load-in relative" style={{ animationDelay: "300ms" }}>
            <div
              aria-hidden
              className="pointer-events-none absolute -top-9 -right-2 z-20 hidden sm:block lg:-top-14"
            >
              <Mascot
                className="h-auto w-28 drop-shadow-2xl lg:w-36"
                sizes="(min-width: 1024px) 144px, 112px"
              />
            </div>
            <LiveTicker />
          </div>
        </div>
      </Container>
    </section>
  );
}
