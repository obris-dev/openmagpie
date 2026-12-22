/** A sign-in or sign-up field's error, under it (DESIGN.md: errors sit under
 * the field they belong to); `id` is what the field's `aria-describedby`
 * names, so a screen reader reads it with the field. Nothing when there's no
 * error. */
export function FieldError({ id, message }: { id: string; message?: string }) {
  if (!message) return null;
  return (
    <p id={id} className="mt-2 text-sm text-red-600 dark:text-red-400">
      {message}
    </p>
  );
}
