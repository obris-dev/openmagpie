import type { Metadata } from "next";
import { EyeIcon } from "@heroicons/react/24/outline";
import { PageState } from "@magpie/ui";

export const metadata: Metadata = { title: "Watches | OpenMagpie" };

export default function WatchesPage() {
  return <PageState icon={EyeIcon} title="Watches" subtitle="Your watches and their action chains. Until this screen lands, magpie watch list in the CLI shows them." />;
}
