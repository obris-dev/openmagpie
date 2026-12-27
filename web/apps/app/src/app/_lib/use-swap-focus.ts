"use client";

import { useEffect, useRef, type Dispatch, type SetStateAction } from "react";

/** A page's on and off buttons that swap places (a feed's Pause and Resume,
 * a watch's Pause and Start): after a switch this page made, through
 * `switchTo`, the focus moves to the one now showing (the old button, or the
 * drawer's or dialog's opener, is gone). A drawer or dialog hands the focus
 * back to its opener as it unmounts, so one that switched it calls
 * `overlaySwitched`, and its `afterLeave` calls `afterOverlay`, which then
 * moves the focus to the one showing (a no-op when it didn't switch). */
export function useSwapFocus<T>(isOn: boolean, set: Dispatch<SetStateAction<T>>) {
  const onRef = useRef<HTMLButtonElement>(null);
  const offRef = useRef<HTMLButtonElement>(null);
  const switched = useRef(false);
  function switchTo(next: SetStateAction<T>) {
    switched.current = true;
    set(next);
  }
  const isOnNow = useRef(isOn);
  useEffect(() => {
    isOnNow.current = isOn;
    if (!switched.current) return;
    switched.current = false;
    (isOn ? onRef : offRef).current?.focus();
  }, [isOn]);
  // A switch that left it on or off as it was moves nothing: drop the mark
  // after the render it caused, so a later flip from elsewhere (the page
  // read again) doesn't take the focus.
  useEffect(() => {
    switched.current = false;
  });
  const fromOverlay = useRef(false);
  function overlaySwitched() {
    fromOverlay.current = true;
  }
  function afterOverlay() {
    if (!fromOverlay.current) return;
    fromOverlay.current = false;
    // After the unmount's own focus return, which runs once afterLeave has.
    setTimeout(() => (isOnNow.current ? onRef : offRef).current?.focus());
  }
  return { onRef, offRef, switchTo, overlaySwitched, afterOverlay };
}
