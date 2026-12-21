import {
  useLayoutEffect,
  useRef,
  useState,
  type ReactNode,
  type CSSProperties,
} from "react";
import { createPortal } from "react-dom";
import { ChevronDown, Check, X, type LucideIcon } from "lucide-react";
import defaults from "./defaults.json";

export type Kind = keyof typeof defaults;
export type Rule = {
  method_type: Kind;
  params: Record<string, boolean | string | number>;
  enabled: boolean;
  method_id: string;
};
export function newRule(kind: Kind): Rule {
  return {
    method_type: kind,
    enabled: true,
    method_id: crypto.randomUUID(),
    params: { ...defaults[kind] },
  };
}
export type Settings = {
  mode: string;
  sidebar: boolean;
  compact: boolean;
  highlight: boolean;
  show_images: boolean;
};
export type Status = "Ready" | "Unchanged" | "Invalid" | "Skipped" | "Conflict";
export type Row = {
  path: string;
  folder: boolean;
  name: string;
  new_name: string;
  status: Status;
  error: string | null;
};
export type Plan = { rows: Row[]; revision: number };
export function quantity(n: number, noun: string) {
  return n + " " + noun + (n === 1 ? "" : "s");
}
export function noun(rows: Row[]) {
  return rows.some((r) => r.folder)
    ? rows.some((r) => !r.folder)
      ? "item"
      : "folder"
    : "file";
}

export function IconButton({
  icon: Icon,
  label,
  onClick,
  disabled = false,
  className = "",
}: {
  icon: LucideIcon;
  label: string;
  onClick: () => void;
  disabled?: boolean;
  className?: string;
}) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      className={"icon " + className}
      disabled={disabled}
      onClick={onClick}
    >
      <Icon />
    </button>
  );
}

export function Popup({
  trigger,
  label,
  children,
  className = "",
  align = "left",
}: {
  trigger: ReactNode;
  label: string;
  children: ReactNode;
  className?: string;
  align?: "left" | "right";
}) {
  const [open, set] = useState(false);
  const btn = useRef<HTMLButtonElement>(null),
    panel = useRef<HTMLDivElement>(null);
  const [style, place] = useState<CSSProperties>({});
  useLayoutEffect(() => {
    if (!open) return;
    const anchor = btn.current!,
      pop = panel.current!;
    const pos = anchor.getBoundingClientRect();
    const left = align === "right" ? pos.right - pop.offsetWidth : pos.left;
    const top =
      pos.bottom + pop.offsetHeight + 12 > innerHeight
        ? pos.top - pop.offsetHeight - 6
        : pos.bottom + 6;
    place({
      left: Math.max(6, Math.min(left, innerWidth - pop.offsetWidth - 6)),
      top: Math.max(6, top),
    });
    function outside(e: Event) {
      if (!anchor.contains(e.target as Node) && !pop.contains(e.target as Node))
        set(false);
    }
    function dismiss() {
      set(false);
    }
    function key(e: KeyboardEvent) {
      if (e.key === "Escape") {
        e.preventDefault();
        set(false);
        anchor.focus();
      }
      if (["ArrowDown", "ArrowUp"].includes(e.key)) {
        e.preventDefault();
        const items = Array.from(
          pop.querySelectorAll<HTMLButtonElement>("button:not(:disabled)"),
        );
        const i = items.indexOf(document.activeElement as HTMLButtonElement);
        items[
          (i + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length
        ]?.focus();
      }
    }
    pop
      .querySelector<HTMLButtonElement>("button:not(:disabled)")
      ?.focus({ preventScroll: true });
    document.addEventListener("pointerdown", outside, true);
    document.addEventListener("focusin", outside);
    window.addEventListener("resize", dismiss);
    document.addEventListener("keydown", key);
    return () => {
      document.removeEventListener("pointerdown", outside, true);
      document.removeEventListener("focusin", outside);
      window.removeEventListener("resize", dismiss);
      document.removeEventListener("keydown", key);
    };
  }, [open, align]);
  return (
    <>
      <button
        ref={btn}
        aria-expanded={open}
        aria-label={label}
        title={label}
        className={className}
        onClick={() => set(!open)}
      >
        {trigger}
      </button>
      {open &&
        createPortal(
          <div
            ref={panel}
            className="popup"
            style={style}
            role="group"
            aria-label={label}
            onClick={(e) => {
              if ((e.target as Element).closest("button:not([data-stay])")) {
                set(false);
                btn.current?.focus();
              }
            }}
          >
            {children}
          </div>,
          document.body,
        )}
    </>
  );
}
export function Option({
  checked,
  children,
  onClick,
}: {
  checked: boolean;
  children: ReactNode;
  onClick: () => void;
}) {
  return (
    <button data-stay aria-pressed={checked} onClick={onClick}>
      <span className="checkslot">{checked && <Check />}</span>
      {children}
    </button>
  );
}
export function Select({
  value,
  options,
  onChange,
  label,
}: {
  value: string;
  options: string[];
  onChange: (v: string) => void;
  label: string;
}) {
  return (
    <span className="select">
      <select
        aria-label={label}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      >
        {options.map((o) => (
          <option value={o} key={o}>
            {o === "Name" ? "Filename only" : o}
          </option>
        ))}
      </select>
      <ChevronDown />
    </span>
  );
}
export type Message = {
  title: string;
  body: string;
  action?: string;
  accept?: () => void;
};
export function Dialog({
  message,
  close,
}: {
  message: Message;
  close: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => {
    ref.current?.showModal();
  }, []);
  return (
    <dialog ref={ref} onCancel={close} aria-labelledby="message">
      <div className="flex">
        <h2 id="message">{message.title}</h2>
        <IconButton
          label="Close dialog"
          icon={X}
          className="plain"
          onClick={close}
        />
      </div>
      <p>{message.body}</p>
      <div className="buttons">
        {message.accept && <button onClick={close}>Cancel</button>}
        <button
          className="primary"
          onClick={() => {
            close();
            message.accept?.();
          }}
        >
          {message.action || "OK"}
        </button>
      </div>
    </dialog>
  );
}
