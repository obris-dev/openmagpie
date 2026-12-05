import { webRoutes } from "@magpie/api-utils";
import { PageState } from "@magpie/ui";

import { LinkButton } from "../_components/link-button";

/** notFound() inside the app shell: styled, with a way back. */
export default function AppNotFound() {
  return (
    <PageState title="Page not found" subtitle="It may have been deleted, or the link is wrong.">
      <LinkButton size="sm" href={webRoutes.home}>
        Back to Activity
      </LinkButton>
    </PageState>
  );
}
