import type { Metadata } from "next";
import { RssIcon } from "@heroicons/react/24/outline";
import { PageState } from "@magpie/ui";

export const metadata: Metadata = { title: "Feeds | OpenMagpie" };

export default function FeedsPage() {
  return <PageState icon={RssIcon} title="Feeds" subtitle="Your feeds and their sources. Until this screen lands, magpie feed list in the CLI shows them." />;
}
