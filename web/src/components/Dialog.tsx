"use client";

import { AlertDialog, Dialog } from "radix-ui";
import { useRef, type ReactNode } from "react";
import { Button } from "./Button";

// The Radix primitives, wrapped the way shadcn/ui wraps them and styled only
// with this app's tokens (DESIGN.md, "Dialogs"). Radix supplies the parts that
// must not be hand-built: the focus trap, Escape and the page behind made
// inert.
//
// Focus going back to the button that opened the dialog is ours to do. Radix
// sends it to its own `Trigger`, and these dialogs have none: they are opened
// by the case's action buttons through `open`. Without this, closing a dialog
// left focus on nothing and the next Tab started from the top of the page.
function useFocusBack() {
  const opener = useRef<HTMLElement | null>(null);
  return {
    // Fires before focus moves into the dialog, so this is still the opener.
    onOpenAutoFocus: () => {
      opener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    },
    onCloseAutoFocus: (event: Event) => {
      event.preventDefault();
      if (opener.current?.isConnected) opener.current.focus();
    },
  };
}

const SCRIM = "scrim fixed inset-0 z-20 bg-scrim/50";
const PANEL =
  "sheet fixed z-20 mx-auto flex max-h-[32rem] max-w-[48ch] flex-col gap-4 bg-surface p-6 text-sm shadow-lift";

type Shared = { open: boolean; onOpenChange: (open: boolean) => void; title: string; description: string };

/** A dialog that asks for a choice. Clicking beside it, or Escape, closes it. */
export function ChoiceDialog({ open, onOpenChange, title, description, children }: Shared & { children: ReactNode }) {
  const focus = useFocusBack();
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className={SCRIM} />
        <Dialog.Content className={PANEL} {...focus}>
          <Dialog.Title className="title text-xl">{title}</Dialog.Title>
          <Dialog.Description className="text-muted">{description}</Dialog.Description>
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

/** Something opened from a list on a phone, over the list it came from. It is
 *  as much of the page as a column is on a desk, so it has the page's own
 *  background and scrolls. "Close" comes first for a keyboard: starting in a
 *  field would open the phone's own keyboard over half of it. */
export function Sheet({ open, onOpenChange, title, description, children }: Shared & { children: ReactNode }) {
  const focus = useFocusBack();
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className={SCRIM} />
        <Dialog.Content
          className="sheet fixed z-20 mx-auto flex max-h-11/12 max-w-2xl flex-col gap-6 overflow-y-auto overscroll-contain bg-background px-4 pt-4 pb-8 text-sm shadow-lift sm:p-6"
          {...focus}
        >
          <header className="flex flex-col gap-1">
            <div className="flex items-start justify-between gap-4">
              <Dialog.Title className="title pt-1 text-3xl leading-tight">{title}</Dialog.Title>
              <Dialog.Close asChild>
                <Button kind="quiet">Close</Button>
              </Dialog.Close>
            </div>
            <Dialog.Description className="text-base">{description}</Dialog.Description>
          </header>
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

/** A dialog before something that cannot be taken back. It opens with the way
 *  out focused, and a click beside it does nothing. */
export function ConfirmDialog({
  open, onOpenChange, title, description, confirm, cancel, onConfirm,
}: Shared & { confirm: string; cancel: string; onConfirm: () => void }) {
  const focus = useFocusBack();
  return (
    <AlertDialog.Root open={open} onOpenChange={onOpenChange}>
      <AlertDialog.Portal>
        <AlertDialog.Overlay className={SCRIM} />
        <AlertDialog.Content className={PANEL} {...focus}>
          <AlertDialog.Title className="title text-xl">{title}</AlertDialog.Title>
          <AlertDialog.Description className="text-muted">{description}</AlertDialog.Description>
          <div className="flex flex-wrap gap-2">
            <AlertDialog.Action asChild>
              <Button kind="primary" onClick={onConfirm}>{confirm}</Button>
            </AlertDialog.Action>
            <AlertDialog.Cancel asChild>
              <Button>{cancel}</Button>
            </AlertDialog.Cancel>
          </div>
        </AlertDialog.Content>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  );
}
