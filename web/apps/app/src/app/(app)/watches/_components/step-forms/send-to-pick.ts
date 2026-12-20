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

  /** The one to pick now that `found` was read (itself, from `found`, so its
   * caller has what was read, not only its id), once; null when none. */
  landed<T extends { id: string }>(found: readonly T[]): T | null {
    const id = this.saved;
    const picked = id === null ? undefined : found.find((saved) => saved.id === id);
    if (!picked) return null;
    this.saved = null;
    return picked;
  }
}
