import { WatchActionDeliveryStateSchema, type WatchActionDeliveryWire } from "@magpie/schema";
import { formatCount } from "@magpie/ui";

type DeliveryState = WatchActionDeliveryWire["state"];
const DELIVERY = WatchActionDeliveryStateSchema.enum;

/** How a delivery attempt reads by its state: where it went ("Delivered to" /
 * "Tried") and what it carried ("What it delivered" / "What it tried to send").
 * Every state has words, so a new one is a type error until it does. */
const ATTEMPT: Record<DeliveryState, { to: string; carried: string }> = {
  [DELIVERY.succeeded]: { to: "Delivered to", carried: "What it delivered" },
  [DELIVERY.failed]: { to: "Tried", carried: "What it tried to send" },
  [DELIVERY.errored]: { to: "Tried", carried: "What it tried to send" },
  [DELIVERY.pending]: { to: "Sending to", carried: "What it's sending" },
};

/** The run's latest delivery attempt as grid facts: where it went as hit (a
 * method alone says nowhere, so only with a host), how it was answered
 * ("Result HTTP 200", for every delivering kind alike; none when the call never
 * got an answer), and the batch it went in when it held more than this post. */
export function deliveryFacts(delivery: WatchActionDeliveryWire | null): { label: string; value: string }[] {
  if (!delivery) return [];
  const words = ATTEMPT[delivery.state];
  return [
    ...(delivery.target_host ? [{ label: words.to, value: `${delivery.method} ${delivery.target_host}` }] : []),
    ...(delivery.http_status != null ? [{ label: "Result", value: `HTTP ${delivery.http_status}` }] : []),
    ...(delivery.item_count > 1 ? [{ label: "In a batch of", value: `${formatCount(delivery.item_count)} posts` }] : []),
  ];
}

/** The label over what an attempt carried for this post. */
export function carriedLabel(delivery: WatchActionDeliveryWire | null): string {
  return ATTEMPT[delivery?.state ?? DELIVERY.succeeded].carried;
}
