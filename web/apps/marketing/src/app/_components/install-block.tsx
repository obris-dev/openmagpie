import { InstallCommand, type InstallCommandPlacement } from "@magpie/ui";
import { siteMeta } from "@magpie/api-utils/site";
import { links } from "../_lib/constants";
import { GithubLink } from "./github-link";

/** The install command with the GitHub link under it, as the hero and the
 * closing section show it. */
export function InstallBlock({
  placement,
}: {
  placement: InstallCommandPlacement;
}) {
  return (
    <>
      <InstallCommand command={siteMeta.installCommand} placement={placement} />
      <p className="mt-3 text-sm text-ink-subtle dark:text-paper/55">
        <GithubLink
          href={links.quickstart}
          iconClassName="mr-1 inline-block size-3.5 align-[-0.15em]"
          className="font-medium text-ink-muted underline-offset-4 hover:text-ink hover:underline dark:text-paper/70 dark:hover:text-paper"
        >
          View on GitHub
        </GithubLink>
      </p>
    </>
  );
}
