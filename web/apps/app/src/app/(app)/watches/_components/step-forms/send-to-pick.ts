/** Which saved webhook Send to picks after New webhook: the one created in
 * the Settings tab it opened, once a list read holds it. Kept until then, so
 * a read that's replaced by a later one (coming back to this tab) or that
 * fails doesn't lose it; anything picked in between cancels it. */
export class NewWebhookPick {
  private awaiting = false;
  private saved: string | null = null;

  /** New webhook was opened from here: the next one created is the pick. */
  opened(): void {
    this.awaiting = true;
    this.saved = null;
  }

  /** Another tab saved webhook `id` (`created` when new). */
  heard(id: string, created: boolean): void {
    if (!created || !this.awaiting) return;
    this.awaiting = false;
    this.saved = id;
  }

  /** Something else was picked: a webhook saved later isn't this choice. */
  choseOther(): void {
    this.awaiting = false;
    this.saved = null;
  }

  /** The webhook to pick now that `found` was read, once; null when none. */
  landed(found: readonly { id: string }[]): string | null {
    const id = this.saved;
    if (id === null || !found.some((webhook) => webhook.id === id)) return null;
    this.saved = null;
    return id;
  }
}
