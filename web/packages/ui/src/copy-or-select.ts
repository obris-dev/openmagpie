export const COPY_OUTCOME = {
  COPIED: "copied",
  // The browser refused clipboard access: the text is selected instead.
  SELECTED: "selected",
} as const;
export type CopyOutcome = (typeof COPY_OUTCOME)[keyof typeof COPY_OUTCOME];

/** Copy with `write`; when the browser refuses (an insecure context, a denied
 * permission), run `select` so the keyboard shortcut copies it instead. */
export async function copyOrSelect(
  write: () => Promise<void>,
  select: () => void,
): Promise<CopyOutcome> {
  try {
    await write();
    return COPY_OUTCOME.COPIED;
  } catch {
    select();
    return COPY_OUTCOME.SELECTED;
  }
}
