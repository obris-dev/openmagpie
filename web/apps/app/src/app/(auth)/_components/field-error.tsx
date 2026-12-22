import { fieldMessageId } from "@magpie/ui";

/** A sign-in or sign-up field's error, under it (DESIGN.md: errors sit under
 * the field they belong to), as `FormField` shows one: at its field's
 * `fieldMessageId(htmlFor)`, the id the field's `aria-describedby` names,
 * and announced as it appears (`role="alert"`), since a refusal naming only
 * fields leaves the box above the form empty. Nothing when there's no
 * error. */
export function FieldError({ htmlFor, message }: { htmlFor: string; message?: string }) {
  if (!message) return null;
  return (
    <p id={fieldMessageId(htmlFor)} role="alert" className="mt-2 text-sm text-danger">
      {message}
    </p>
  );
}
