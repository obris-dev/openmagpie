"use client";

import { useId, useState, type ComponentType, type ReactNode } from "react";
import Link from "next/link";
import { Dialog, DialogBackdrop, DialogPanel } from "@headlessui/react";
import {
  ArrowLeftIcon,
  Bars3Icon,
  ChevronDownIcon,
  UserCircleIcon,
  XMarkIcon,
} from "@heroicons/react/24/outline";
import { PH_NO_CAPTURE_CLASS } from "../analytics-constants";
import { cn } from "../cn";
import { Emblem } from "../logo";
import { Dropdown, DropdownButton, DropdownItem, DropdownMenu } from "../dropdown";
import { SIDEBAR_ATTRIBUTE, SIDEBAR_COLLAPSE_KEY, SIDEBAR_COLLAPSED, SIDEBAR_STORED } from "./constants";
import { PanelLeftIcon } from "./panel-left-icon";

/** The app shell: fixed sidebar (nav, on the page's own ground) + sticky top header (actions +
 * profile menu) + content area, ported from OpenBower's. The mobile drawer
 * is a Headless UI Dialog; the profile menu is the Headless UI Dropdown.
 * Links are next/link, so moving between sections is a client-side
 * transition that keeps the shell mounted. Navigation/userNavigation are
 * data, so screens stay declarative. */

export type SidebarNavItem = {
  name: string;
  href: string;
  icon: ComponentType<{ className?: string }>;
  current?: boolean;
};

/** A group of nav items under an optional heading (Settings' "Sending",
 * "Account"); the app's own nav is one group with none. */
export type SidebarNavSection = { heading?: string; items: SidebarNavItem[] };

/** A link back out of a section of the app with its own nav ("Back to
 * app" from Settings), drawn first. */
export type SidebarBackLink = { name: string; href: string };

// A menu entry either navigates (href, a client-side transition) or acts (onClick).
export type SidebarUserNavItem = { name: string; href: string } | { name: string; onClick: () => void };

/** The nav as the sidebar draws it (desktop, its collapsed rail, the phone
 * drawer): the back link when there is one, then each section, its heading
 * hidden on the rail where there's no room for words. */
function NavSections({
  sections,
  back,
  collapsible = false,
  onNavigate,
}: {
  sections: SidebarNavSection[];
  back?: SidebarBackLink;
  collapsible?: boolean;
  onNavigate?: () => void;
}) {
  const railHidden = collapsible && "[[data-sidebar=collapsed]_&]:hidden";
  return (
    <div className="space-y-4">
      {back && (
        <Link
          href={back.href}
          onClick={onNavigate}
          title={collapsible ? back.name : undefined}
          className={cn(
            "-mx-2 flex items-center gap-x-3 rounded-sm px-2 py-1.5 text-sm font-medium text-foreground hover:bg-wash",
            collapsible && "[[data-sidebar=collapsed]_&]:justify-center",
          )}
        >
          <ArrowLeftIcon aria-hidden className="h-[18px] w-[18px] shrink-0" />
          <span className={cn(railHidden)}>{back.name}</span>
        </Link>
      )}
      {sections.map((section, index) => (
        <NavSection
          key={section.heading ?? index}
          section={section}
          railHidden={railHidden}
          collapsible={collapsible}
          onNavigate={onNavigate}
        />
      ))}
    </div>
  );
}

/** One section: its heading names its list, so a screen reader hears the
 * group ("Sending, list") rather than one flat run of links. */
function NavSection({
  section,
  railHidden,
  collapsible,
  onNavigate,
}: {
  section: SidebarNavSection;
  railHidden: string | false;
  collapsible: boolean;
  onNavigate?: () => void;
}) {
  const headingId = useId();
  return (
    <div className="space-y-1">
      {section.heading && (
        <p id={headingId} className={cn("pb-0.5 text-xs text-muted", railHidden)}>
          {section.heading}
        </p>
      )}
      <NavItems
        navigation={section.items}
        collapsible={collapsible}
        onNavigate={onNavigate}
        labelledBy={section.heading ? headingId : undefined}
      />
    </div>
  );
}

function NavItems({
  navigation,
  collapsible = false,
  onNavigate,
  labelledBy,
}: {
  navigation: SidebarNavItem[];
  collapsible?: boolean;
  onNavigate?: () => void;
  labelledBy?: string;
}) {
  return (
    <ul role="list" aria-labelledby={labelledBy} className="-mx-2 space-y-1">
      {navigation.map((item) => (
        <li key={item.name}>
          <Link
            href={item.href}
            onClick={onNavigate}
            aria-current={item.current ? "page" : undefined}
            title={collapsible ? item.name : undefined}
            className={cn(
              item.current
                ? "bg-wash text-foreground [&>svg]:text-signal"
                : "text-muted hover:bg-wash hover:text-foreground",
              "flex items-center gap-x-3 rounded-sm px-2 py-1.5 text-sm font-medium",
              collapsible && "[[data-sidebar=collapsed]_&]:justify-center",
            )}
          >
            <item.icon aria-hidden className="h-[18px] w-[18px] shrink-0" />
            {collapsible ? <span className="[[data-sidebar=collapsed]_&]:hidden">{item.name}</span> : item.name}
          </Link>
        </li>
      ))}
    </ul>
  );
}

export function Sidebar({
  children,
  brand = "OpenMagpie",
  homeHref = "/",
  navigation = [],
  back,
  navLabel = "Main",
  userNavigation = [],
  account = {},
  headerActions,
}: {
  children: ReactNode;
  brand?: string;
  homeHref?: string;
  /** The nav, in sections (one unheaded section for a plain list). */
  navigation?: SidebarNavSection[];
  /** A link back out, drawn first (Settings' "Back to app"). */
  back?: SidebarBackLink;
  /** What the nav is called for a screen reader ("Main", "Settings"). */
  navLabel?: string;
  userNavigation?: SidebarUserNavItem[];
  account?: { email?: string };
  headerActions?: ReactNode;
}) {
  const [drawerOpen, setDrawerOpen] = useState(false);

  // Collapse is NOT React state: SidebarHeadScript stamps data-sidebar on
  // <html> before first paint and every variant difference below is CSS
  // keyed off that attribute, so server HTML (which cannot know the
  // preference) never paints the wrong variant. State here would flash:
  // SSR always renders the default, hydration is after first paint.
  function toggleCollapsed() {
    const root = document.documentElement;
    const wasCollapsed = root.getAttribute(SIDEBAR_ATTRIBUTE) === SIDEBAR_COLLAPSED;
    if (wasCollapsed) root.removeAttribute(SIDEBAR_ATTRIBUTE);
    else root.setAttribute(SIDEBAR_ATTRIBUTE, SIDEBAR_COLLAPSED);
    try {
      window.localStorage.setItem(SIDEBAR_COLLAPSE_KEY, wasCollapsed ? SIDEBAR_STORED.EXPANDED : SIDEBAR_STORED.COLLAPSED);
    } catch {
      // Preference just doesn't persist (private mode etc.).
    }
  }

  const closeDrawer = () => setDrawerOpen(false);

  // A function, not one element: inside the drawer the link must also close
  // it, since navigation is client-side and the shell stays mounted.
  const brandMark = (onNavigate?: () => void) => (
    <Link
      href={homeHref}
      onClick={onNavigate}
      className="flex min-w-0 items-center gap-2 font-brand text-base font-semibold text-foreground"
    >
      <Emblem size={24} />
      <span className="truncate">{brand}</span>
    </Link>
  );

  return (
    // Content and any fixed page chrome (e.g. an action footer) share the
    // sidebar's width through --sidebar-w, so the reflow is one number:
    // push, never overlay.
    <div className="min-h-dvh bg-canvas [--sidebar-w:18rem] [[data-sidebar=collapsed]_&]:[--sidebar-w:4rem]">
      {/* Mobile drawer: a Headless UI Dialog, so it is a real modal (role,
          aria-modal, focus trap, Escape, focus return, scroll lock, the page
          behind inert). The backdrop is decorative; Dialog closes on an
          outside click itself. */}
      <Dialog open={drawerOpen} onClose={setDrawerOpen} className="relative z-50 lg:hidden">
        <DialogBackdrop
          transition
          className="fixed inset-0 bg-ink/40 transition-opacity duration-200 data-closed:opacity-0"
        />
        <DialogPanel
          transition
          aria-label="Navigation"
          className="fixed inset-y-0 left-0 flex w-72 flex-col gap-y-5 overflow-y-auto border-r border-hairline bg-canvas px-4 pb-4 transition duration-200 data-closed:-translate-x-full"
        >
          <div className="flex h-14 shrink-0 items-center justify-between">
            {brandMark(closeDrawer)}
            <button type="button" onClick={closeDrawer} className="p-2 text-muted hover:text-foreground">
              <span className="sr-only">Close sidebar</span>
              <XMarkIcon aria-hidden className="h-5 w-5" />
            </button>
          </div>
          <nav aria-label={navLabel} className="flex flex-1 flex-col">
            <NavSections sections={navigation} back={back} onNavigate={closeDrawer} />
          </nav>
        </DialogPanel>
      </Dialog>

      {/* Desktop sidebar: the page's own ground with a hairline edge (it
          follows the theme); icon rail when collapsed, full when expanded;
          content reflows. */}
      <div className="hidden transition-[width] duration-200 lg:fixed lg:inset-y-0 lg:z-40 lg:flex lg:w-[var(--sidebar-w)] lg:flex-col">
        <div className="flex grow flex-col gap-y-5 overflow-y-auto border-r border-hairline bg-canvas px-4 pb-4 [[data-sidebar=collapsed]_&]:px-2">
          {/* Rail top, the reference affordance: the monogram at rest,
              the panel icon on hover; one click expands. Both tops are in
              the DOM; the html attribute picks one. */}
          <button
            type="button"
            onClick={toggleCollapsed}
            title="Expand sidebar"
            className="group/rail hidden h-14 shrink-0 items-center justify-center [[data-sidebar=collapsed]_&]:flex"
          >
            <span className="group-hover/rail:hidden">
              <Emblem size={24} />
            </span>
            <PanelLeftIcon aria-hidden className="hidden h-5 w-5 text-muted group-hover/rail:block" />
          </button>
          <div className="flex h-14 shrink-0 items-center justify-between [[data-sidebar=collapsed]_&]:hidden">
            {brandMark()}
            <button
              type="button"
              onClick={toggleCollapsed}
              title="Collapse sidebar"
              className="rounded-sm p-1.5 text-muted hover:bg-wash hover:text-foreground"
            >
              <PanelLeftIcon aria-hidden className="h-5 w-5" />
            </button>
          </div>
          <nav aria-label={navLabel} className="flex flex-1 flex-col">
            <NavSections sections={navigation} back={back} collapsible />
          </nav>
        </div>
      </div>

      {/* Header + content */}
      <div className="transition-[padding] duration-200 lg:pl-[var(--sidebar-w)]">
        <div className="sticky top-0 z-30 flex h-14 shrink-0 items-center gap-x-4 border-b border-hairline bg-canvas px-4 sm:px-6 lg:px-8">
          <button
            type="button"
            onClick={() => setDrawerOpen(true)}
            className="-m-2.5 p-2.5 text-foreground lg:hidden"
          >
            <span className="sr-only">Open sidebar</span>
            <Bars3Icon aria-hidden className="h-5 w-5" />
          </button>
          <div aria-hidden className="h-6 w-px bg-hairline lg:hidden" />

          <div className="flex flex-1 items-center justify-end gap-x-4 lg:gap-x-6">
            {headerActions}
            <div aria-hidden className="hidden lg:block lg:h-6 lg:w-px lg:bg-hairline" />

            {/* Profile dropdown (the behavior layer owns focus + dismiss) */}
            <Dropdown>
              <DropdownButton className="flex items-center gap-x-1 rounded-sm p-1.5 hover:bg-wash">
                <span className="sr-only">Open user menu</span>
                <UserCircleIcon aria-hidden className="h-6 w-6 text-muted" />
                <ChevronDownIcon aria-hidden className="h-4 w-4 text-muted" />
              </DropdownButton>
              <DropdownMenu anchor="bottom end" className="w-64 py-0">
                {account.email && (
                  // The account email must never reach analytics autocapture.
                  <div className={cn(PH_NO_CAPTURE_CLASS, "flex items-center gap-x-3 border-b border-hairline px-4 py-3")}>
                    <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-signal text-sm font-medium text-ink">
                      {account.email.charAt(0).toUpperCase()}
                    </span>
                    <span className="truncate text-sm text-foreground">{account.email}</span>
                  </div>
                )}
                {userNavigation.map((item) =>
                  "onClick" in item ? (
                    <DropdownItem key={item.name} onClick={item.onClick}>
                      {item.name}
                    </DropdownItem>
                  ) : (
                    <DropdownItem key={item.name} href={item.href}>
                      {item.name}
                    </DropdownItem>
                  ),
                )}
              </DropdownMenu>
            </Dropdown>
          </div>
        </div>

        <main className="min-h-[calc(100dvh-3.5rem)]">{children}</main>
      </div>
    </div>
  );
}
