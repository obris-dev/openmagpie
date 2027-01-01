"use client";

import { Button, Dialog } from "@magpie/ui";

/** A delete of the default connection of its kind while others are left: refused
 * (the server's `default_delete_refused`), so the dialog says what to do
 * first instead of asking. */
export function DefaultDeleteDialog({ name, open, onClose }: { name: string; open: boolean; onClose: () => void }) {
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="This connection is the default"
      footer={
        <Button variant="outline" onClick={onClose}>
          Close
        </Button>
      }
    >
      <p className="text-sm text-foreground">
        <strong className="font-semibold">{name}</strong> is the default connection. Make another connection the
        default first, then delete this one.
      </p>
    </Dialog>
  );
}
