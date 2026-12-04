import type { Metadata } from "next";
import { BoltIcon } from "@heroicons/react/24/outline";
import { PageState } from "@magpie/ui";

export const metadata: Metadata = { title: "Activity | OpenMagpie" };

export default function ActivityPage() {
  return <PageState icon={BoltIcon} title="Activity" subtitle="Matches from every watch land here, newest first. Until this screen lands, magpie activity list in the CLI shows them." />;
}
