"use client";

import {
  Dialog as HeadlessDialog,
  DialogBackdrop,
  DialogPanel,
  DialogTitle,
  Description,
  Transition,
} from "@headlessui/react";
import { Fragment, useState, type ReactNode } from "react";

import { Button } from "./button";
import { cn } from "./cn";
import { FormActions } from "./form-actions";

const WIDTH = {
  sm: "max-w-md",
  md: "max-w-xl",
  lg: "max-w-3xl",
  xl: "max-w-5xl",
} as const;

export interface DialogProps {
  open: boolean;
  onClose: () => void;
  title: string;
  /** One line under the title saying what this is for. */
  description?: ReactNode;
  children?: ReactNode;
  /** The actions, right-aligned under the content (cancel first, the main
   * action last); stacked on a phone, the main action on top. */
  footer?: ReactNode;
  /** On its own line above the actions: why the main action is off, or what
   * went wrong. */
  footerNote?: ReactNode;
  /** Runs once the dialog has closed and handed the focus back to its
   * opener, as the Drawer's does. */
  afterLeave?: () => void;
  size?: keyof typeof WIDTH;
}

/** A modal: a real one (focus trap, Escape, focus return, scroll lock, the
 * page behind inert), via Headless UI. It floats, so it is the one place
 * besides menus and toasts with a larger radius and a shadow (DESIGN.md).
 * Tall content scrolls inside the panel; the footer stays put. */
export function Dialog({
  open,
  onClose,
  title,
  description,
  children,
  footer,
  footerNote,
  size = "sm",
  afterLeave,
}: DialogProps) {
  return (
    <Transition show={open} appear as={Fragment} afterLeave={afterLeave}>
      <HeadlessDialog onClose={onClose} className="relative z-50">
        <DialogBackdrop
          transition
          className="fixed inset-0 bg-ink/40 transition-opacity duration-150 data-closed:opacity-0"
        />
        <div className="fixed inset-0 flex items-end justify-center p-4 sm:items-center">
          <DialogPanel
            transition
            className={cn(
              "flex max-h-[calc(100dvh-2rem)] w-full flex-col rounded-lg border border-hairline bg-canvas shadow-lg",
              "transition duration-150 data-closed:translate-y-2 data-closed:opacity-0",
              WIDTH[size],
            )}
          >
            <div className="px-6 pt-5">
              <DialogTitle className="text-base font-semibold text-foreground">
                {title}
              </DialogTitle>
              {description && (
                <Description className="mt-1 text-sm text-muted">
                  {description}
                </Description>
              )}
            </div>
            {children && (
              <div className="min-h-0 flex-1 overflow-y-auto px-6 pt-4">
                {children}
              </div>
            )}
            {footer && (
              <FormActions note={footerNote} className="px-6 pt-5 pb-5">
                {footer}
              </FormActions>
            )}
          </DialogPanel>
        </div>
      </HeadlessDialog>
    </Transition>
  );
}

export interface ConfirmDialogProps {
  open: boolean;
  onClose: () => void;
  title: string;
  /** What happens, plainly, including what can't be undone. */
  children: ReactNode;
  /** The action's name, the same word as the button that opened it ("Delete"). */
  confirmLabel: string;
  /** Shown on the button while the action runs ("Deleting…"). */
  busyLabel?: string;
  busy?: boolean;
  /** `danger` for a destructive action (a red button). */
  tone?: "danger" | "default";
  onConfirm: () => void;
}

/** "Are you sure?" for an action that is hard to undo: what will happen, a
 * Cancel and the action itself. The caller runs the action and closes it,
 * shows a refusal the user can act on inside it (via `children`), or, when a
 * refusal leaves nothing to confirm, swaps it for a plain `Dialog` with
 * Close (DESIGN.md, "Forms and drawers"). */
export function ConfirmDialog({
  open,
  onClose,
  title,
  children,
  confirmLabel,
  busyLabel,
  busy = false,
  tone = "danger",
  onConfirm,
}: ConfirmDialogProps) {
  return (
    <Dialog
      open={open}
      onClose={busy ? () => {} : onClose}
      title={title}
      footer={
        <>
          <Button variant="outline" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button
            variant={tone === "danger" ? "danger" : "primary"}
            loading={busy}
            onClick={onConfirm}
          >
            {busy && busyLabel ? busyLabel : confirmLabel}
          </Button>
        </>
      }
    >
      <div className="text-sm text-foreground">{children}</div>
    </Dialog>
  );
}

export interface DeleteDialogProps {
  open: boolean;
  onClose: () => void;
  /** What kind of record, lower case ("feed", "watch"): the title says "Delete feed". */
  noun: string;
  /** Which one: named in the body, so a long name never crowds the title. */
  name: string;
  /** What deleting it means, when it isn't "This can't be undone." (a copy
   * of something kept elsewhere: "The signal stays in OpenBower."). */
  outcome?: string;
  busy?: boolean;
  onConfirm: () => void;
}

/** Every delete's confirm, worded one way (the Stripe model): the title names
 * the kind of record, the body names which one and that it is permanent (or,
 * for a copy of something kept elsewhere, what stays). Deleting a record takes
 * its parts with it, so the body doesn't list them. */
export function DeleteDialog({
  open,
  onClose,
  noun,
  name,
  outcome,
  busy = false,
  onConfirm,
}: DeleteDialogProps) {
  return (
    <ConfirmDialog
      open={open}
      onClose={onClose}
      title={`Delete ${noun}`}
      confirmLabel="Delete"
      busyLabel="Deleting…"
      busy={busy}
      onConfirm={onConfirm}
    >
      <DeleteQuestion name={name} outcome={outcome} />
    </ConfirmDialog>
  );
}

/** The delete confirm's question, for a caller that builds its own dialog
 * around it (one that also shows a loading state or a refusal in place). */
export function DeleteQuestion({
  name,
  outcome = "This can't be undone.",
}: {
  name: string;
  outcome?: string;
}) {
  return (
    <p>
      Are you sure you want to delete{" "}
      <strong className="font-semibold">{name}</strong>? {outcome}
    </p>
  );
}

export interface RemoveDialogProps<T> {
  /** The record to remove from its parent, or null while none is asked for. */
  target: T | null;
  onClose: () => void;
  /** What kind of part, lower case ("step", "feed"): the title says "Remove step". */
  noun: string;
  /** Which one, named in the body ("Step 3: Filter"). */
  name: (target: T) => string;
  /** Where it's removed from, after the name (" from this watch"), if said. */
  from?: string;
  /** What removing it does, after the question. */
  note: (target: T) => ReactNode;
  busy?: boolean;
  onConfirm: (target: T) => void;
}

/** Taking one part out of a record (a step from a watch, a feed from a
 * watch), worded like a delete: the title names the kind of part, the body
 * which one and what goes with it. It keeps showing the last one while it
 * closes, so it never goes blank on the way out. */
export function RemoveDialog<T>({
  target,
  onClose,
  noun,
  name,
  from = "",
  note,
  busy = false,
  onConfirm,
}: RemoveDialogProps<T>) {
  const [shown, setShown] = useState(target);
  // Adjusted while rendering (not in an effect): the newest asked-for one,
  // kept after `target` goes back to null.
  if (target !== null && target !== shown) setShown(target);
  return (
    <ConfirmDialog
      open={target !== null}
      onClose={onClose}
      title={`Remove ${noun}`}
      confirmLabel={`Remove ${noun}`}
      busyLabel="Removing…"
      busy={busy}
      onConfirm={() => target !== null && onConfirm(target)}
    >
      {shown !== null && (
        <p>
          Remove <strong className="font-semibold">{name(shown)}</strong>
          {from}? {note(shown)}
        </p>
      )}
    </ConfirmDialog>
  );
}
