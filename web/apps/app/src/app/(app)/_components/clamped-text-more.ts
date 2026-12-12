/** Where the rest of a cut text opens (`ClampedText`): in place (a drawer,
 * where a dialog would stack on it) or in a dialog (a page's Details column,
 * which stays bounded). Its own module, not the component's: a server page
 * reading it from a "use client" file gets a client reference, not the value. */
export const MORE = { IN_PLACE: "in-place", DIALOG: "dialog" } as const;
export type More = (typeof MORE)[keyof typeof MORE];
