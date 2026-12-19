/** Which saved thing Send to picks after it opened Settings to make one (a
 * webhook's New webhook, a signal's Import signal): the one created in that
 * Settings tab, once a list read holds it. Kept until then, so a read that's
 * replaced by a later one (coming back to this tab) or that fails doesn't
 * lose it; anything picked in between cancels it. */
export class NewSavedPick {
  private awaiting = false;
  private saved: string | null = null;

  /** Settings was opened from here to make one: the next one created is the pick. */
  opened(): void {
    this.awaiting = true;
    this.saved = null;
  }

  /** Another tab saved `id` (`created` when new). */
  heard(id: string, created: boolean): void {
    if (!created || !this.awaiting) return;
    this.awaiting = false;
    this.saved = id;
  }

  /** Something else was picked: one saved later isn't this choice. */
  choseOther(): void {
    this.awaiting = false;
    this.saved = null;
  }

  /** The one to pick now that `found` was read, once; null when none. */
  landed(found: readonly { id: string }[]): string | null {
    const id = this.saved;
    if (id === null || !found.some((saved) => saved.id === id)) return null;
    this.saved = null;
    return id;
  }
}
