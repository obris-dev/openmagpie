import type { Metadata } from "next";
import { Cog6ToothIcon } from "@heroicons/react/24/outline";
import { PageState } from "@magpie/ui";

export const metadata: Metadata = { title: "Settings | OpenMagpie" };

export default function SettingsPage() {
  return <PageState icon={Cog6ToothIcon} title="Settings" subtitle="Engines, connections (OpenBower), CLI tokens, and telemetry." />;
}
