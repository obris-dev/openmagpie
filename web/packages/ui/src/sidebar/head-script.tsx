import { SIDEBAR_ATTRIBUTE, SIDEBAR_COLLAPSE_KEY, SIDEBAR_COLLAPSED, SIDEBAR_STORED } from "./constants";

// Blocking script, ThemeHeadScript's sibling: stamps the remembered
// sidebar state on <html> BEFORE first paint. The Sidebar renders its
// collapsed/expanded variants purely from this attribute (CSS, not React
// state), so server HTML is variant-neutral and there is no
// expanded-then-snap flash while hydration catches up.
// The interpolated values are module constants, JSON-encoded as JS literals.
const SCRIPT = `try{if(localStorage.getItem(${JSON.stringify(SIDEBAR_COLLAPSE_KEY)})===${JSON.stringify(SIDEBAR_STORED.COLLAPSED)})document.documentElement.setAttribute(${JSON.stringify(SIDEBAR_ATTRIBUTE)},${JSON.stringify(SIDEBAR_COLLAPSED)})}catch(e){}`;

export function SidebarHeadScript() {
  return <script dangerouslySetInnerHTML={{ __html: SCRIPT }} suppressHydrationWarning />;
}
