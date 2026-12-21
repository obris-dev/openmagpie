"use client";

import { createContext, use, useState, type ReactNode } from "react";
import {
  DndContext,
  DragOverlay,
  MeasuringStrategy,
  MouseSensor,
  useDraggable,
  useDroppable,
  useSensor,
  useSensors,
  type CollisionDetection,
  type DragEndEvent,
  type Modifier,
} from "@dnd-kit/core";
import { cn } from "@magpie/ui";

import { isPlainClick } from "@/app/_lib/plain-click";
import { REFUSED_ROW, ROW_CONTROL_SELECTOR, ROW_LINK_SELECTOR } from "@/app/_lib/row-link";
import { rankForGap } from "../_lib/step-forms";
import { STEP_LINE } from "./add-step-menu";

// Distance, not delay: a press on the row stays a click (it opens the step)
// until it has travelled far enough to be a drag (as OpenBower's column drag).
const DRAG_ACTIVATION_DISTANCE = 8;

/** What a press on a step's row that isn't a drag is for: its own controls
 * (Edit, its menu, a count's link, the line that adds a step) keep their
 * clicks. The row's own link, stretched over it, is the row: a press on it
 * can still become a drag. */
const ROW_CONTROLS = `button, input, select, textarea, ${ROW_CONTROL_SELECTOR}, a:not(${ROW_LINK_SELECTOR})`;

/** The mouse, from anywhere on a step's row but its own controls, at any
 * width. Mouse only: a touch screen scrolls and taps, and moves a step from
 * its menu (a browser sends no mouse moves while a finger drags). */
class RowMouseSensor extends MouseSensor {
  static override activators: (typeof MouseSensor.activators)[number][] = [
    {
      eventName: "onMouseDown",
      handler: ({ nativeEvent: event, currentTarget }, { onActivation }) => {
        // A modifier is the browser's (a new tab, the link's own menu).
        if (!isPlainClick(event)) return false;
        const target = event.target;
        if (!(target instanceof Element)) return false;
        // Only the row itself: what's portaled out of it (its menu) bubbles
        // here in React's tree, but isn't in the row.
        if (!(currentTarget instanceof Element && currentTarget.contains(target))) return false;
        if (target.closest(ROW_CONTROLS)) return false;
        onActivation?.({ event });
        return true;
      },
    },
  ];
}

/** Swallow the click a drop ends with, so letting go over the row's link
 * never opens the step: the next click (if one comes) in this task. */
function swallowNextClick() {
  const swallow = (event: MouseEvent) => {
    event.preventDefault();
    event.stopPropagation();
  };
  window.addEventListener("click", swallow, { capture: true, once: true });
  setTimeout(() => window.removeEventListener("click", swallow, { capture: true }), 0);
}

/** After Escape the button's still down: swallow the click its release ends
 * with too, so letting go over the row doesn't open the step. */
function swallowClickOnRelease() {
  window.addEventListener("mouseup", swallowNextClick, { capture: true, once: true });
}

/** The gap a drop goes into, by its place: gap 0 is above the first step,
 * gap N below the last (`rankForGap`), carried as its droppable's data. */
const GAP = "gap-";
type GapData = { gap: number };

// The gaps are measured again every so often while a step is dragged (and
// only then), not once as it starts: rows change height as their counts
// load, and a read can land mid-drag.
const MEASURE_GAPS = { droppable: { strategy: MeasuringStrategy.WhileDragging, frequency: 100 } };

// How far past the list a pointer can be and still drop: beyond it, letting
// go puts the step back.
const DROP_REACH = 48;

/** Where on the dragged row it was grabbed, from its top-left. */
type Grab = { x: number; y: number };

/** The gap nearest the pointer, by its line: where the pointer is, whatever
 * the copy's size or where the row was grabbed. None when the pointer is
 * well off the list. The pointer is found from the dragged box and where it
 * was grabbed (`grab`), in the same frame as the gaps as the page scrolls
 * under a drag near its edge (dnd-kit's own pointer is the screen's). */
const gapNearestThePointer = (grab: Grab): CollisionDetection => ({ droppableContainers, droppableRects, collisionRect }) => {
  const x = collisionRect.left + grab.x;
  const y = collisionRect.top + grab.y;
  const gaps = droppableContainers.flatMap((container) => {
    const rect = droppableRects.get(container.id);
    return rect ? [{ container, rect }] : [];
  });
  if (gaps.length === 0) return [];
  const rects = gaps.map((gap) => gap.rect);
  const off =
    x < Math.min(...rects.map((rect) => rect.left)) - DROP_REACH ||
    x > Math.max(...rects.map((rect) => rect.right)) + DROP_REACH ||
    y < Math.min(...rects.map((rect) => rect.top)) - DROP_REACH ||
    y > Math.max(...rects.map((rect) => rect.bottom)) + DROP_REACH;
  if (off) return [];
  return gaps
    .map(({ container, rect }) => ({
      id: container.id,
      data: { droppableContainer: container, value: Math.abs(rect.top + rect.height / 2 - y) },
    }))
    .sort((a, b) => a.data.value - b.data.value);
};

/** The step being dragged, where it started, and where on its row it was
 * grabbed; nothing when none is. */
type Drag = { id: string; from: number; grab: Grab };
const Dragging = createContext<Drag | null>(null);
const NO_GRAB: Grab = { x: 0, y: 0 };

/** Whether a step is being dragged, for what hides while it is (the lines
 * that add a step). */
export function useDragging(): boolean {
  return use(Dragging) !== null;
}

// The copy follows the pointer, just below and right of it wherever the row
// was grabbed, so the line where it would land stays in sight. Only how the
// copy shows: a drop is judged by the pointer (`gapNearestThePointer`).
const COPY_OFFSET = { x: 16, y: 20 };
const besideThePointer: Modifier = ({ transform, activatorEvent, activeNodeRect }) => {
  const pressed = pointOf(activatorEvent);
  if (!pressed || !activeNodeRect) return transform;
  return {
    ...transform,
    x: transform.x + pressed.x - activeNodeRect.left + COPY_OFFSET.x,
    y: transform.y + pressed.y - activeNodeRect.top + COPY_OFFSET.y,
  };
};

/** Where a drag's press was, on screen; none before one (this also runs as
 * the page renders on the server, where there's no `MouseEvent`). */
function pointOf(event: Event | null): { x: number; y: number } | null {
  return event && "clientX" in event && "clientY" in event
    ? { x: Number(event.clientX), y: Number(event.clientY) }
    : null;
}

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
 * "Editing a watch's steps"): a step lifts from anywhere on its row, a copy of it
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
  const sensors = useSensors(useSensor(RowMouseSensor, { activationConstraint: { distance: DRAG_ACTIVATION_DISTANCE } }));
  const [dragging, setDragging] = useState<Drag | null>(null);

  function dropped({ active, over }: DragEndEvent) {
    setDragging(null);
    swallowNextClick();
    // Let go off the list: it stays put.
    if (!over) return;
    const from = ids.indexOf(String(active.id));
    // Its step gone under the drag (a read landed without it): nothing to move.
    if (from < 0) return;
    const { gap } = over.data.current as GapData;
    const rank = rankForGap(from, gap);
    if (rank !== null) onMove(String(active.id), rank);
  }

  return (
    <DndContext
      sensors={sensors}
      accessibility={NOT_FOR_A_SCREEN_READER}
      collisionDetection={gapNearestThePointer(dragging?.grab ?? NO_GRAB)}
      measuring={MEASURE_GAPS}
      onDragStart={({ active, activatorEvent }) => {
        const start = active.rect.current.initial;
        const pressed = pointOf(activatorEvent);
        const grab = start && pressed ? { x: pressed.x - start.left, y: pressed.y - start.top } : NO_GRAB;
        setDragging({ id: String(active.id), from: ids.indexOf(String(active.id)), grab });
      }}
      onDragEnd={dropped}
      onDragCancel={() => {
        setDragging(null);
        swallowClickOnRelease();
      }}
    >
      {/* Where it started, by the order as it stands now (a read can land mid-drag). */}
      <Dragging value={dragging && { ...dragging, from: ids.indexOf(dragging.id) }}>{children}</Dragging>
      <DragOverlay modifiers={[besideThePointer]} dropAnimation={null}>
        {dragging && (
          <div className="cursor-grabbing rounded-lg border border-hairline bg-surface px-3 py-3 shadow-lg">
            {overlay(dragging.id)}
          </div>
        )}
      </DragOverlay>
    </DndContext>
  );
}

/** One step's row in `StepDragList`: dragged from anywhere on it by mouse
 * (its number shows a grip on hover, `StepNumber`'s `grip`), its place
 * dimmed while it's dragged, and the gap above it (and below it, for the
 * last) a drop can land in. `movable`: there's somewhere to move it (not a
 * watch's only step). `refused`: a move just refused named it (tinted). */
export function StepDragRow({
  id,
  index,
  last,
  movable,
  refused,
  className,
  children,
}: {
  id: string;
  index: number;
  last: boolean;
  movable: boolean;
  refused: boolean;
  className: string;
  children: ReactNode;
}) {
  const { setNodeRef, listeners, isDragging } = useDraggable({ id, disabled: !movable });
  return (
    <li
      ref={setNodeRef}
      {...listeners}
      className={cn(className, movable && "cursor-grab", isDragging && "opacity-35", refused && REFUSED_ROW)}
    >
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
  const { setNodeRef, isOver } = useDroppable({ id: `${GAP}${gap}`, data: { gap } satisfies GapData });
  const lit = isOver && dragging !== null && rankForGap(dragging.from, gap) !== null;
  return (
    <div
      ref={setNodeRef}
      aria-hidden
      className={cn(
        "pointer-events-none absolute inset-x-0 z-20 h-6",
        below ? "-bottom-3" : "-top-3",
        STEP_LINE,
        lit && "before:bg-accent",
      )}
    />
  );
}
