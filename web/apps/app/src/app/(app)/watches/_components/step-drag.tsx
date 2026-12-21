"use client";

import { createContext, use, useState, type ReactNode } from "react";
import {
  DndContext,
  DragOverlay,
  MouseSensor,
  closestCenter,
  useDraggable,
  useDroppable,
  useSensor,
  useSensors,
  type DragEndEvent,
  type Modifier,
} from "@dnd-kit/core";
import { cn } from "@magpie/ui";

import { rankForGap } from "../_lib/step-forms";

// Distance, not delay: a press on the grip stays a click until it has
// travelled far enough to be a drag (as OpenBower's column drag).
const DRAG_ACTIVATION_DISTANCE = 8;

/** The gap a drop goes into, by its place: gap 0 is above the first step,
 * gap N below the last (`rankForGap`). */
const GAP = "gap-";

/** The step being dragged, and where it started; nothing when none is. */
const Dragging = createContext<{ id: string; from: number } | null>(null);

/** Whether a step is being dragged, for what hides while it is (the lines
 * that add a step). */
export function useDragging(): boolean {
  return use(Dragging) !== null;
}

// The copy follows the pointer up and down (a step moves in the list), set
// a little right of the step and just under the pointer, so the line where it
// would land stays in sight. Only the copy: a drop is judged by the row.
const COPY_OFFSET = { x: 24, y: 28 };
const besideTheLine: Modifier = ({ transform }) => ({ ...transform, x: COPY_OFFSET.x, y: transform.y + COPY_OFFSET.y });

// A screen reader isn't told to drag: its way to move a step is the menu, and
// the grip is hidden from it. dnd-kit's own words would say to press Space.
const NOT_FOR_A_SCREEN_READER = {
  screenReaderInstructions: { draggable: "" },
  announcements: {
    onDragStart: () => undefined,
    onDragOver: () => undefined,
    onDragEnd: () => undefined,
    onDragCancel: () => undefined,
  },
};

/** The watch page's steps, dragged by mouse to another place (DESIGN.md,
 * "Editing a watch's steps"): a step lifts by its grip, a copy of it
 * (`overlay`) follows the pointer while its place dims, the line between
 * steps where it would land lights up, and a drop moves it there (`onMove`,
 * its place once moved); Escape puts it back. Mouse only: a phone and a
 * keyboard move a step from its menu. */
export function StepDragList({
  ids,
  onMove,
  overlay,
  children,
}: {
  /** The steps' ids, in the chain's order. */
  ids: readonly string[];
  onMove: (id: string, rank: number) => void;
  overlay: (id: string) => ReactNode;
  children: ReactNode;
}) {
  const sensors = useSensors(useSensor(MouseSensor, { activationConstraint: { distance: DRAG_ACTIVATION_DISTANCE } }));
  const [dragging, setDragging] = useState<{ id: string; from: number } | null>(null);

  function dropped({ active, over }: DragEndEvent) {
    setDragging(null);
    const from = ids.indexOf(String(active.id));
    const gap = typeof over?.id === "string" && over.id.startsWith(GAP) ? Number(over.id.slice(GAP.length)) : null;
    if (from < 0 || gap === null) return;
    const rank = rankForGap(from, gap);
    if (rank !== null) onMove(String(active.id), rank);
  }

  return (
    <DndContext
      sensors={sensors}
      accessibility={NOT_FOR_A_SCREEN_READER}
      collisionDetection={closestCenter}
      onDragStart={({ active }) => setDragging({ id: String(active.id), from: ids.indexOf(String(active.id)) })}
      onDragEnd={dropped}
      onDragCancel={() => setDragging(null)}
    >
      <Dragging value={dragging}>{children}</Dragging>
      <DragOverlay modifiers={[besideTheLine]} dropAnimation={null}>
        {dragging && (
          <div className="rounded-lg border border-hairline bg-canvas px-3 py-3 shadow-lg">{overlay(dragging.id)}</div>
        )}
      </DragOverlay>
    </DndContext>
  );
}

/** One step's row in `StepDragList`: its grip (a mouse's handle, left of its
 * number, shown on hover; hidden from a screen reader, whose way is the
 * menu), its place dimmed while it's dragged, and the gap above it (and
 * below it, for the last) a drop can land in. `refused`: a move just refused
 * named it (tinted). */
export function StepDragRow({
  id,
  index,
  last,
  refused,
  className,
  children,
}: {
  id: string;
  index: number;
  last: boolean;
  refused: boolean;
  className: string;
  children: ReactNode;
}) {
  const { setNodeRef, setActivatorNodeRef, listeners, isDragging } = useDraggable({ id });
  return (
    <li ref={setNodeRef} className={cn(className, isDragging && "opacity-35", refused && "before:bg-danger-wash")}>
      <span
        ref={setActivatorNodeRef}
        {...listeners}
        aria-hidden
        className="absolute top-4 -left-7 hidden size-6 cursor-grab place-items-center rounded-sm text-muted hover:bg-wash hover:text-foreground sm:group-hover:grid"
      >
        <GripIcon />
      </span>
      <DropGap gap={index} />
      {last && <DropGap gap={index + 1} below />}
      {children}
    </li>
  );
}

/** Where a drop lands, on the line between two steps (where "+ Add a step"
 * sits): lit while the dragged step is over it, but never for the step's
 * own two gaps, where it would stay put. */
function DropGap({ gap, below = false }: { gap: number; below?: boolean }) {
  const dragging = use(Dragging);
  const { setNodeRef, isOver } = useDroppable({ id: `${GAP}${gap}` });
  const lit = isOver && dragging !== null && rankForGap(dragging.from, gap) !== null;
  return (
    <div
      ref={setNodeRef}
      aria-hidden
      className={cn(
        "pointer-events-none absolute inset-x-0 z-20 h-6",
        below ? "-bottom-3" : "-top-3",
        "before:absolute before:inset-x-0 before:top-1/2 before:h-0.5 before:-translate-y-1/2 before:content-['']",
        lit && "before:bg-accent",
      )}
    />
  );
}

function GripIcon() {
  return (
    <svg viewBox="0 0 20 20" fill="currentColor" aria-hidden className="size-4">
      {[6, 10, 14].flatMap((y) => [7.5, 12.5].map((x) => <circle key={`${x}-${y}`} cx={x} cy={y} r={1.4} />))}
    </svg>
  );
}
