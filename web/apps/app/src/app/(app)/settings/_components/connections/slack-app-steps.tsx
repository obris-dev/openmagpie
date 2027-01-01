"use client";

import { useEffect, useState } from "react";
import { RESULT, connectionActions } from "@magpie/api-utils";
import type { SlackAppResponse } from "@magpie/schema";
import { Button, buttonClasses } from "@magpie/ui";

import { OutboundLink } from "@/app/(app)/_components/outbound-link";
import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { ReadFailed } from "../../../_components/read-failed";

/** Where Slack's Create New App page is: a link the server gives that leads
 * anywhere else is read as a failed read, never opened. */
const SLACK_APPS = "https://api.slack.com/";

const CREATE_LABEL = "Create the Slack app";

/** How a new Slack connection's app is made (DESIGN.md, "Connections made in
 * another service"): Slack's own create page, opened with OpenMagpie's app
 * manifest filled in (read from the server, which keeps the manifest), then
 * the token to copy and the invite, naming the bot as the manifest does. */
export function SlackAppSteps() {
  // undefined: reading; null: the read failed.
  const [app, setApp] = useState<SlackAppResponse | null | undefined>(undefined);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      const res = await connectionActions.slackApp();
      if (cancelled || redirectIfUnauthenticated(res)) return;
      setApp(res.status === RESULT.OK && res.data.create_url.startsWith(SLACK_APPS) ? res.data : null);
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, [attempt]);

  return (
    <section aria-labelledby="slack-app-steps" className="rounded-sm border border-hairline px-3.5 py-3 text-sm">
      <h3 id="slack-app-steps" className="font-medium text-foreground">
        Make the Slack app
      </h3>
      <ol className="mt-2 list-decimal space-y-2 pl-5 text-muted marker:text-muted">
        <li>
          <p>Create it in Slack for the workspace you pick, with its settings filled in.</p>
          {app === null ? (
            <ReadFailed
              words="Couldn't read the Slack app's settings."
              onRetry={() => {
                setApp(undefined);
                setAttempt((now) => now + 1);
              }}
              className="mt-2"
            />
          ) : app === undefined ? (
            <Button type="button" variant="outline" size="sm" loading className="mt-2">
              {CREATE_LABEL}
            </Button>
          ) : (
            <OutboundLink
              href={app.create_url}
              className={buttonClasses({ variant: "outline", size: "sm" }, "mt-2 hover:no-underline")}
            >
              {CREATE_LABEL}
            </OutboundLink>
          )}
        </li>
        <li>Install it to the workspace, then copy the Bot User OAuth Token under OAuth &amp; Permissions.</li>
        {/* The bot's name comes with the link; until it's read, the step waits. */}
        {app && (
          <li>
            In each channel it posts in, type{" "}
            <code className="font-mono text-foreground">/invite @{app.bot_name}</code>.
          </li>
        )}
      </ol>
    </section>
  );
}
