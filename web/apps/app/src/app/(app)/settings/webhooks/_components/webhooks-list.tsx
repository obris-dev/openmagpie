"use client";

import { useEffect, useEffectEvent, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { EllipsisHorizontalIcon } from "@heroicons/react/20/solid";
import { EDIT_PARAM, FAILURE, NEW_PARAM, RESULT, webRoutes, webhookActions } from "@magpie/api-utils";
import type { WebhookListResponse, WebhookWire } from "@magpie/schema";
import {
  Button,
  Dropdown,
  DropdownButton,
  DropdownItem,
  DropdownMenu,
  EmptyState,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  useNotification,
} from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { ROW_ICON_BUTTON } from "@/app/_lib/icon-button";
import { useDrawer } from "@/app/_lib/use-drawer";
import { useKeysetList } from "@/app/_lib/use-keyset-list";
import { shownHost } from "@/app/_lib/webhook-target";
import { ListFooter } from "../../../_components/list-footer";
import { PAGE_WIDTH, PageFrame } from "../../../_components/page-frame";
import { PageHeader } from "../../../_components/page-header";
import { DeleteInUseDialog, useDeleteTarget } from "../../_components/delete-in-use-dialog";
import { WEBHOOKS_AREA } from "../../_lib/settings-areas";
import { WEBHOOK_RESOURCE } from "../_lib/webhook-resource";
import { WebhookDrawer } from "./webhook-drawer";


/** Settings | Webhooks: the account's saved webhooks, newest first (the
 * server's first page, then more by keyset), each with where it sends. A
 * name opens its Edit drawer (no detail surface of its own); a row's ⋯ edits
 * or deletes it. */
export function WebhooksList({ initialPage }: { initialPage: WebhookListResponse }) {
  const list = useKeysetList<WebhookWire>(initialPage, (after) => webhookActions.list(after));
  const webhooks = list.items ?? [];
  const drawer = useDrawer();
  const notify = useNotification();
  const [editing, setEditing] = useState<WebhookWire | null>(null);
  const deleting = useDeleteTarget<WebhookWire>();

  function create() {
    setEditing(null);
    drawer.show();
  }

  // Opened to add one or edit one (a step's New webhook or Edit in Settings,
  // in a new tab): that drawer opens at once, and the address drops the ask
  // so a reload doesn't repeat it. One to edit past the first page is read.
  const router = useRouter();
  const params = useSearchParams();
  const askedNew = params.get(NEW_PARAM) !== null;
  const askedEdit = params.get(EDIT_PARAM);
  const openedAsked = useRef(false);
  const openAsked = useEffectEvent(async () => {
    router.replace(webRoutes.settingsWebhooks);
    if (askedNew) return create();
    if (!askedEdit) return;
    const listed = webhooks.find((webhook) => webhook.id === askedEdit);
    if (listed) return edit(listed);
    const res = await webhookActions.get(askedEdit);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status === RESULT.OK) return edit(res.data);
    // Gone (deleted since the link was made): the list is all there is to show.
    if (res.reason === FAILURE.MISSING) return;
    notify({ title: "Couldn't open the webhook", body: res.message, isError: true });
  });
  useEffect(() => {
    if ((!askedNew && !askedEdit) || openedAsked.current) return;
    openedAsked.current = true;
    void openAsked();
  }, [askedNew, askedEdit]);

  function edit(webhook: WebhookWire) {
    setEditing(webhook);
    drawer.show();
  }

  const newButton = (
    <Button size="sm" onClick={create}>
      New webhook
    </Button>
  );

  return (
    <PageFrame width={PAGE_WIDTH.LIST}>
      <PageHeader title={WEBHOOKS_AREA.name} actions={newButton} />
      {webhooks.length === 0 ? (
        <EmptyState title="No webhooks yet" subtitle="Set one up once: where it sends and how it signs in.">
          {newButton}
        </EmptyState>
      ) : (
        <div>
          <Table>
            <TableHead>
              <TableRow>
                <TableHeader>Name</TableHeader>
                <TableHeader>Sends to</TableHeader>
                <TableHeader>
                  <span className="sr-only">Actions</span>
                </TableHeader>
              </TableRow>
            </TableHead>
            <TableBody>
              {webhooks.map((webhook) => (
                <TableRow key={webhook.id}>
                  <TableCell className="w-full max-w-0">
                    {/* The name opens its Edit drawer, as a feed's name opens its
                        page: a saved webhook has no page of its own. */}
                    <button
                      type="button"
                      onClick={() => edit(webhook)}
                      aria-haspopup="dialog"
                      className="block max-w-full truncate text-left font-medium text-foreground hover:underline"
                    >
                      {webhook.name}
                    </button>
                  </TableCell>
                  {/* Cut short on a phone, so a long host never squeezes the name. */}
                  <TableCell className="max-w-32 truncate font-mono text-[13px] text-muted sm:max-w-xs">
                    <span title={shownHost(webhook.url)}>{shownHost(webhook.url)}</span>
                  </TableCell>
                  <TableCell className="w-0">
                    <Dropdown>
                      <DropdownButton className={ROW_ICON_BUTTON}>
                        <span className="sr-only">Actions for {webhook.name}</span>
                        <EllipsisHorizontalIcon aria-hidden className="size-5" />
                      </DropdownButton>
                      <DropdownMenu className="w-40">
                        <DropdownItem onClick={() => edit(webhook)}>Edit</DropdownItem>
                        <DropdownItem onClick={() => deleting.ask(webhook)} className="text-danger">
                          Delete
                        </DropdownItem>
                      </DropdownMenu>
                    </Dropdown>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          <ListFooter shown={webhooks.length} noun={WEBHOOK_RESOURCE.noun} {...list} />
        </div>
      )}
      {drawer.mounted && (
        <WebhookDrawer
          key={drawer.key}
          webhook={editing ?? undefined}
          open={drawer.open}
          onClose={drawer.close}
          afterLeave={drawer.afterLeave}
          onSaved={() => list.reload()}
          onGone={() => {
            drawer.close();
            list.reload();
            if (editing) notify({ title: `${editing.name} was deleted` });
          }}
        />
      )}
      {deleting.target && (
        <DeleteInUseDialog
          key={deleting.target.opening}
          kind={WEBHOOK_RESOURCE}
          id={deleting.target.record.id}
          name={deleting.target.record.name}
          open={deleting.open}
          onClose={deleting.close}
          onDeleted={() => list.reload()}
        />
      )}
    </PageFrame>
  );
}
