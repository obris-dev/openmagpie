import type { Metadata } from "next";
import { RunItYourself } from "./_components/run-it-yourself";

export const metadata: Metadata = {
  title: "Run OpenMagpie yourself | OpenMagpie",
};

/** On a hosted deployment the middleware rewrites every page here. */
export default function Page() {
  return <RunItYourself />;
}
