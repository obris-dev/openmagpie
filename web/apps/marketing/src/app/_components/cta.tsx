import { Emblem, Mascot } from "@magpie/ui";
import { WaitlistForm } from "./waitlist-form";
import { Container, Heading, Lead } from "./section";
import { GithubLink } from "./github-link";

export function Cta() {
  return (
    <section id="waitlist" className="relative">
      <Container className="py-20 sm:py-28">
        <div className="reveal relative overflow-hidden rounded-3xl border border-ink/10 bg-paper-soft px-6 py-16 sm:px-14 dark:border-paper/10 dark:bg-ink-soft">
          <div
            aria-hidden
            className="pointer-events-none absolute inset-0 opacity-[0.4] [background-image:linear-gradient(rgba(0,183,195,0.06)_1px,transparent_1px),linear-gradient(90deg,rgba(0,183,195,0.06)_1px,transparent_1px)] [background-size:40px_40px] [mask-image:radial-gradient(ellipse_at_center,black,transparent_80%)]"
          />
          <div
            aria-hidden
            className="pointer-events-none absolute -right-6 -bottom-10 hidden sm:block"
          >
            <Mascot
              className="h-auto w-48 opacity-20 mix-blend-multiply lg:w-56 dark:opacity-25 dark:mix-blend-screen"
              sizes="(min-width: 1024px) 224px, 192px"
            />
          </div>
          <div className="relative z-10 max-w-3xl">
            <Emblem size={48} />
            <Heading>Want to click instead of type?</Heading>
            <Lead className="mt-4 max-w-xl">
              We&apos;ll send one email when the UI is ready.
            </Lead>
            <div className="mt-8 max-w-md">
              <WaitlistForm idPrefix="cta" />
            </div>
            <p className="mt-4 text-sm text-ink-subtle dark:text-paper/55">
              Or{" "}
              <GithubLink
                iconClassName="mr-1 inline-block size-3.5 align-[-0.15em]"
                className="font-medium text-ink-muted underline-offset-4 hover:text-ink hover:underline dark:text-paper/70 dark:hover:text-paper"
              >
                install it now
              </GithubLink>{" "}
              and use the CLI.
            </p>
          </div>
        </div>
      </Container>
    </section>
  );
}
