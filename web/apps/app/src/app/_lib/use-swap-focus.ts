"use client";

import { useEffect, useRef, type Dispatch, type SetStateAction } from "react";

/** A page's on and off buttons that swap places (a feed's Pause and Resume,
 * a watch's Pause and Start): after a switch this page made, through
 * `switchTo`, the focus moves to the one now showing (the old button, or the
 * drawer's or dialog's opener, is gone). A drawer or dialog that switched it
 * hands the focus back to its opener as it unmounts, so its `afterLeave`
 * calls `refocus`, which moves it to the one showing once that has run. */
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
  function refocus() {
    setTimeout(() => (isOnNow.current ? onRef : offRef).current?.focus());
  }
  return { onRef, offRef, switchTo, refocus };
}
