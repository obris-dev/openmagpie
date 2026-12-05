// Shared between the Sidebar (toggle writes) and the head script (pre-paint
// read); its own module so the server-rendered script component does not
// import the client component.
export const SIDEBAR_COLLAPSE_KEY = "magpie.sidebar.collapsed";

// The <html> attribute the collapsed state lives on. The Tailwind variants in
// sidebar.tsx spell it out literally (`[[data-sidebar=collapsed]_&]`), since
// class strings must stay static for Tailwind's scanner: keep them in step.
export const SIDEBAR_ATTRIBUTE = "data-sidebar";
export const SIDEBAR_COLLAPSED = "collapsed";

// What SIDEBAR_COLLAPSE_KEY stores.
export const SIDEBAR_STORED = { COLLAPSED: "1", EXPANDED: "0" } as const;
