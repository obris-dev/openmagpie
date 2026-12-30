import type { SVGProps } from "react";

// Slack's colours, as its media kit's mark gives them.
const SLACK_RED = "#e3066a";
const SLACK_BLUE = "#00b3ff";
const SLACK_GREEN = "#41b658";
const SLACK_YELLOW = "#fcc003";

/** Slack's mark in its own colours, from Slack's media kit
 * (slack.com/media-kit, `SLA-Slack-icon-RGB.svg`). Drawn a little inside its
 * box so its filled shapes sit at the weight of heroicons' strokes. Heroicons
 * has no Slack icon. */
export function SlackIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="-42 -42 484 484" {...props}>
      <path fill={SLACK_RED} d="M84.039,252.769c0,23.127-18.893,42.02-42.02,42.02S0,275.896,0,252.769s18.893-42.02,42.02-42.02h42.02v42.02Z" />
      <path fill={SLACK_RED} d="M105.212,252.769c0-23.127,18.893-42.02,42.02-42.02s42.02,18.893,42.02,42.02v105.212c0,23.127-18.893,42.02-42.02,42.02s-42.02-18.893-42.02-42.02c0,0,0-105.212,0-105.212Z" />
      <path fill={SLACK_BLUE} d="M147.231,84.039c-23.127,0-42.02-18.893-42.02-42.02S124.104,0,147.231,0s42.02,18.893,42.02,42.02v42.02h-42.02Z" />
      <path fill={SLACK_BLUE} d="M147.231,105.212c23.127,0,42.02,18.893,42.02,42.02s-18.893,42.02-42.02,42.02H42.02c-23.127,0-42.02-18.893-42.02-42.02s18.893-42.02,42.02-42.02c0,0,105.212,0,105.212,0Z" />
      <path fill={SLACK_GREEN} d="M315.961,147.231c0-23.127,18.893-42.02,42.02-42.02s42.02,18.893,42.02,42.02-18.893,42.02-42.02,42.02h-42.02v-42.02Z" />
      <path fill={SLACK_GREEN} d="M294.788,147.231c0,23.127-18.893,42.02-42.02,42.02s-42.02-18.893-42.02-42.02V42.02c0-23.127,18.893-42.02,42.02-42.02s42.02,18.893,42.02,42.02v105.212Z" />
      <path fill={SLACK_YELLOW} d="M252.769,315.961c23.127,0,42.02,18.893,42.02,42.02s-18.893,42.02-42.02,42.02-42.02-18.893-42.02-42.02v-42.02h42.02Z" />
      <path fill={SLACK_YELLOW} d="M252.769,294.788c-23.127,0-42.02-18.893-42.02-42.02s18.893-42.02,42.02-42.02h105.212c23.127,0,42.02,18.893,42.02,42.02s-18.893,42.02-42.02,42.02h-105.212Z" />
    </svg>
  );
}
