/** What an empty required field says under it once its form is submitted
 * (DESIGN.md, "Required"). */
export const REQUIRED = "Required";

/** The toast once a record is deleted, by the person or found deleted
 * elsewhere alike (DESIGN.md, Toasts): "Hiring leads was deleted". */
export function deletedTitle(name: string): string {
  return `${name} was deleted`;
}
