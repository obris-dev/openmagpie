import { ArrowRightIcon, CheckIcon, RssIcon } from "@heroicons/react/16/solid";
import { ActivityRowStatusSchema } from "@magpie/schema";
import { StatusDot, cn } from "@magpie/ui";

import { LinkButton } from "@/app/_components/link-button";
import { SECTIONS, SECTION_ORDER } from "../../feeds/_lib/source-sections";
import { StepNumber } from "../../watches/_components/step-number";
import { ROLE_WORDS, STEP_ROLE, kindsOf } from "../../watches/_lib/step-forms";
import { kindLabel } from "../../watches/_lib/steps";
import {
  GUIDE_ACTION,
  GUIDE_PICTURE,
  GUIDE_STATE,
  doneCount,
  guidePicture,
  type GuideAction,
  type GuidePicture,
  type GuideStep,
} from "../_lib/activity-guide";
import { runStatus } from "../_lib/activity-rows";
import { AddStepButton } from "./add-step-button";

/** Activity until the account's first activity (DESIGN.md, "Activity"): one
 * hairline card, the steps on the left (numbered circles on a line: done
 * ones checked in the brand teal, a primary button's fill, the current one
 * ringed in it with the page's one button) and, on the right, a picture of
 * what the current step makes (under the steps on a phone); all done, the
 * first posts on their way. */
export function ActivityGuide({ steps }: { steps: readonly GuideStep[] }) {
  const done = doneCount(steps);
  return (
    <section
      aria-labelledby="activity-guide"
      className="grid overflow-hidden rounded-sm border border-hairline md:grid-cols-2"
    >
      <div className="px-5 py-5 sm:px-6">
        <div className="mb-5 space-y-2">
          <h2 id="activity-guide" className="text-base font-semibold text-foreground">
            Get started
          </h2>
          <p className="flex items-center gap-2.5 text-xs text-muted tabular-nums">
            {done} of {steps.length} done
            <span aria-hidden className="flex gap-1">
              {steps.map((step, index) => (
                <span key={step.key} className={cn("h-1 w-7 rounded-full", index < done ? "bg-signal" : "bg-hairline")} />
              ))}
            </span>
          </p>
        </div>
        <ol>
          {steps.map((step, index) => (
            <GuideRow key={step.key} step={step} n={index + 1} last={index === steps.length - 1} />
          ))}
        </ol>
      </div>
      <div className="border-t border-hairline bg-wash/70 px-5 py-5 sm:px-6 md:border-t-0 md:border-l">
        <Picture picture={guidePicture(steps)} />
      </div>
    </section>
  );
}

function GuideRow({ step, n, last }: { step: GuideStep; n: number; last: boolean }) {
  const done = step.state === GUIDE_STATE.DONE;
  const current = step.state === GUIDE_STATE.CURRENT;
  return (
    <li
      aria-current={current ? "step" : undefined}
      className={cn(
        "relative flex gap-3.5",
        // The line joining each step to the next, behind its circle.
        !last && "pb-5 before:absolute before:top-8 before:bottom-1 before:left-3.5 before:w-px before:bg-hairline",
      )}
    >
      <span
        aria-hidden
        className={cn(
          "relative flex size-7 shrink-0 items-center justify-center rounded-full border text-xs font-medium",
          done
            ? "border-signal bg-signal text-paper"
            : current
              ? "border-signal bg-canvas text-accent ring-3 ring-signal-soft"
              : "border-hairline bg-canvas text-muted",
        )}
      >
        {done ? <CheckIcon className="size-4" /> : n}
      </span>
      <div className="min-w-0 pt-1">
        <p className={cn("text-sm", current ? "font-semibold text-foreground" : done ? "font-medium text-foreground" : "font-medium text-muted")}>
          <span className="sr-only">
            Step {n}
            {done ? ", done" : ""}:{" "}
          </span>
          {step.title}
        </p>
        {!done && <p className="mt-0.5 text-sm text-muted">{step.line}</p>}
        {step.action && (
          <div className="mt-3">
            <GuideButton action={step.action} />
          </div>
        )}
      </div>
    </li>
  );
}

/** Words as one choice: "A", "A or B", "A, B or C". */
function orList(words: string[]): string {
  return words.length < 2 ? (words[0] ?? "") : `${words.slice(0, -1).join(", ")} or ${words.at(-1)}`;
}

const ROW = ActivityRowStatusSchema.enum;
const PICTURE_LABEL = "mb-2.5 text-xs text-muted";
const PICTURE_BOX = "flex items-center gap-2 rounded-sm border border-hairline bg-canvas px-3 py-2.5 text-sm text-foreground";

/** What the current step makes, drawn the way the app draws it. */
function Picture({ picture }: { picture: GuidePicture }) {
  switch (picture) {
    case GUIDE_PICTURE.FEED:
      return <FeedPicture />;
    case GUIDE_PICTURE.WATCH:
      return <WatchPicture />;
    case GUIDE_PICTURE.START:
      return <PostsPicture waiting={false} />;
    case GUIDE_PICTURE.WAITING:
      return <PostsPicture waiting />;
    default:
      throw new Error(`No picture for the guide's ${picture satisfies never} step`);
  }
}

/** Add a feed: the kinds of source a feed follows (the feed drawer's sections). */
function FeedPicture() {
  return (
    <>
      <p className={PICTURE_LABEL}>A feed follows</p>
      <ul className="grid grid-cols-2 gap-2">
        {SECTION_ORDER.map((section) => (
          <li key={section} className={PICTURE_BOX}>
            <RssIcon aria-hidden className="size-4 shrink-0 text-muted" />
            <span className="truncate">{SECTIONS[section].label}</span>
          </li>
        ))}
      </ul>
    </>
  );
}

/** Build a watch: your feeds into a filter and a delivery (their kinds and
 * lines as the Add a step menu says them), out to where you work. */
function WatchPicture() {
  const join = <span aria-hidden className="mx-auto block h-4 w-px bg-edge" />;
  return (
    <>
      <p className={PICTURE_LABEL}>A watch</p>
      <div className={PICTURE_BOX}>
        <RssIcon aria-hidden className="size-4 shrink-0 text-muted" />
        Your feeds
      </div>
      {join}
      <ol className="divide-y divide-hairline rounded-sm border border-hairline bg-canvas text-sm">
        {([STEP_ROLE.FILTER, STEP_ROLE.DELIVERY] as const).map((role, index) => (
          <li key={role} className="flex gap-2.5 px-3 py-2.5">
            <StepNumber n={index + 1} />
            <span className="min-w-0">
              <span className="block font-medium text-foreground">{orList(kindsOf(role).map(kindLabel))}</span>
              <span className="block text-muted">{ROLE_WORDS[role].line}</span>
            </span>
          </li>
        ))}
      </ol>
      {join}
      <div className={PICTURE_BOX}>
        <ArrowRightIcon aria-hidden className="size-4 shrink-0 text-muted" />
        Where you work
      </div>
    </>
  );
}

/** Start it, and all done: the list the page becomes, its posts drawn as
 * placeholders (no made-up posts) with the statuses rows say, waiting once
 * everything's set up. */
function PostsPicture({ waiting }: { waiting: boolean }) {
  return (
    <>
      <p className={PICTURE_LABEL}>{waiting ? "Waiting for the first posts" : "Its first posts"}</p>
      <ul
        aria-hidden
        className={cn("divide-y divide-hairline rounded-sm border border-hairline bg-canvas", waiting && "opacity-60")}
      >
        {[ROW.delivered, ROW.filtered_out, ROW.delivered].map((status, index) => (
          <li key={index} className="flex items-center gap-4 px-3 py-3">
            <span className={cn("min-w-0 flex-1 space-y-1.5", waiting && "motion-safe:animate-pulse")}>
              <span className="block h-2 w-[85%] rounded-full bg-wash-strong" />
              <span className="block h-2 w-[55%] rounded-full bg-wash-strong" />
            </span>
            <StatusDot {...runStatus(status)} />
          </li>
        ))}
      </ul>
    </>
  );
}

/** The current step's button, the page's main action. */
function GuideButton({ action }: { action: GuideAction }) {
  if (action.kind === GUIDE_ACTION.LINK) {
    return (
      <LinkButton href={action.href} size="sm">
        {action.label}
      </LinkButton>
    );
  }
  return <AddStepButton label={action.label} add={action.add} addable={action.addable} variant="primary" />;
}
