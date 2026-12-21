import { useState, useRef, useEffect, type PointerEvent } from "react";
import {
  ArrowLeftRight,
  CaseSensitive,
  Hash,
  TextCursorInput,
  Scissors,
  FilePenLine,
  RemoveFormatting,
  ChevronDown,
  GripVertical,
  ArrowUp,
  ArrowDown,
  Trash2,
  Plus,
  Copy,
  type LucideIcon,
} from "lucide-react";
import { newRule, Popup, Select, type Rule, type Kind } from "./common";

const types: Record<Kind, [string, LucideIcon, string]> = {
  replace: [
    "Find & replace",
    ArrowLeftRight,
    "Replace text or a regular expression",
  ],
  case: ["Change case", CaseSensitive, "Change capitalization"],
  renumber: ["Numbering", Hash, "Insert sequential numbers"],
  add: ["Add text", TextCursorInput, "Insert a prefix, suffix or pattern"],
  new_name: ["New name", FilePenLine, "Build names from a pattern"],
  remove: ["Remove text", Scissors, "Cut characters by position"],
  trim: ["Trim", RemoveFormatting, "Clean up edges and spaces"],
};
function summary({ params: p, method_type: kind }: Rule) {
  const show = (s: unknown, empty: string) =>
    s === " " ? "Space" : s || empty;
  switch (kind) {
    case "replace":
      return show(p.find, "Find text") + " → " + show(p.replace, "Remove");
    case "case":
      return p.apply_to + " · " + p.case;
    case "renumber":
      return p.position + " · Start " + p.start + " · Step " + p.step;
    case "new_name":
      return String(p.pattern || "Empty pattern");
    case "add":
      return p.position + " · " + show(p.text, "Empty");
    case "remove":
      return (
        p.count + " at position " + p.start + (p.from_end ? " from end" : "")
      );
    case "trim":
      return String(p.mode);
  }
}
function Form({ rule, edit }: { rule: Rule; edit: (r: Rule) => void }) {
  const { params: p, method_type: k } = rule;
  function set(key: string, value: string | boolean) {
    edit({ ...rule, params: { ...p, [key]: value } });
  }
  const field = (key: string, title: string, numeric = false) => (
    <label className="field">
      {title}
      <input
        type={numeric ? "number" : "text"}
        spellCheck="false"
        value={String(p[key] ?? "")}
        onChange={(e) => set(key, e.target.value)}
      />
    </label>
  );
  const check = (key: string, title: string) => (
    <label className="check">
      <input
        type="checkbox"
        checked={!!p[key]}
        onChange={(e) => set(key, e.target.checked)}
      />
      {title}
    </label>
  );
  const choice = (key: string, title: string, options: string[]) => (
    <label className={"choice " + key}>
      {title}
      <Select
        label={title}
        value={String(p[key] ?? options[0])}
        options={options}
        onChange={(v) => set(key, v)}
      />
    </label>
  );
  return (
    <div className="form">
      {k === "replace" && (
        <>
          {field("find", "Find")}
          {choice("occurrence", "Occurrence", ["All", "First", "Last", "Nth"])}
          {field("replace", "Replace with")}
          {check("case_sensitive", "Case sensitive")}
          {check("regex", "Regular expression")}
          {p.occurrence === "Nth" && field("nth", "Match number", true)}
        </>
      )}
      {k === "case" &&
        choice("case", "Case", ["Title", "Lower", "Upper", "Sentence"])}
      {k === "trim" && (
        <>
          {choice("mode", "Mode", [
            "Edges",
            "Collapse spaces",
            "Edges and collapse spaces",
          ])}
          {field("characters", "Characters")}
        </>
      )}
      {k === "remove" && (
        <>
          <div className="numbers">
            {field("start", "Start", true)}
            {field("count", "Count", true)}
          </div>
          {check("from_end", "From end")}
        </>
      )}
      {k === "new_name" && (
        <>
          {field("pattern", "Pattern")}
          {check("keep_extension", "Keep extension")}
        </>
      )}
      {k === "add" && field("text", "Text")}
      {(k === "add" || k === "renumber") && (
        <>
          {choice("position", "Position", ["Prefix", "Suffix", "Index"])}
          {p.position === "Index" && field("index", "Index", true)}
          {k === "renumber" && field("separator", "Separator")}
        </>
      )}
      {(k === "add" || k === "new_name" || k === "renumber") && (
        <div className="numbers">
          {field("start", "Start", true)}
          {field("step", "Step", true)}
          {field("pad", "Padding", true)}
        </div>
      )}
      {choice("apply_to", "Apply to", ["Name", "Extension", "Full filename"])}
      {(k === "add" || k === "new_name") && (
        <details>
          <summary>Pattern tags</summary>
          <p>{"<name>  <filename>  <ext>  <num>  <parent>  <date:%Y-%m-%d>"}</p>
        </details>
      )}
    </div>
  );
}

export function Rules({
  rules,
  change,
}: {
  rules: Rule[];
  change: (rules: Rule[]) => void;
}) {
  const [open, expand] = useState<string | null>(rules[0]?.method_id || null);
  const list = useRef<HTMLDivElement>(null);
  const drag = useRef<{ i: number; y: number; target: number } | null>(null);
  const suppressClick = useRef(false);
  const [marker, mark] = useState(-1);
  useEffect(() => {
    list.current
      ?.querySelector(".expanded")
      ?.scrollIntoView({ block: "nearest" });
  }, [open]);
  function move(i: number, j: number) {
    if (i === j) return;
    const copy = rules.slice();
    copy.splice(j, 0, ...copy.splice(i, 1));
    change(copy);
  }
  function track(e: PointerEvent) {
    const d = drag.current,
      box = list.current;
    if (!d || !box || Math.abs(e.clientY - d.y) < 4) return;
    const bounds = box.getBoundingClientRect();
    if (e.clientY < bounds.top + 25) box.scrollTop -= 12;
    if (e.clientY > bounds.bottom - 25) box.scrollTop += 12;
    const cards = Array.from(box.children);
    const pos = cards.findIndex((c) => {
      const b = c.getBoundingClientRect();
      return e.clientY < b.top + b.height / 2;
    });
    const slot = pos === -1 ? cards.length : pos;
    d.target = slot > d.i ? slot - 1 : slot;
    mark(slot);
  }
  function add(rule: Rule, i = rules.length) {
    const copy = rules.slice();
    copy.splice(i, 0, rule);
    change(copy);
    expand(rule.method_id);
  }
  return (
    <aside>
      <div className="flex sideTitle">
        <h2>Rules</h2>
        <span>
          {rules.filter((r) => r.enabled).length} of {rules.length} active
        </span>
      </div>
      <div className="ruleList" ref={list}>
        {rules.map((rule, i) => {
          const { method_id: id, method_type: kind, enabled } = rule;
          const [label, Icon] = types[kind];
          const title =
            kind === "add" && rule.params.position === "Prefix"
              ? "Add prefix"
              : label;
          const active = open === id;
          const edit = (r: Rule) =>
            change(rules.map((old, j) => (i === j ? r : old)));
          return (
            <section
              key={id}
              className={
                "card " +
                (active ? "expanded " : "") +
                (marker === i
                  ? "before"
                  : marker === rules.length && i === marker - 1
                    ? "after"
                    : "")
              }
            >
              <div className="ruleHead">
                <span
                  className="grip"
                  onPointerDown={(e) => {
                    if (
                      !e.currentTarget.contains(e.target as Node) ||
                      e.button !== 0
                    )
                      return;
                    suppressClick.current = false;
                    (e.target as HTMLElement).setPointerCapture(e.pointerId);
                    drag.current = { i, y: e.clientY, target: i };
                  }}
                  onPointerMove={track}
                  onPointerCancel={() => {
                    drag.current = null;
                    mark(-1);
                  }}
                  onPointerUp={(e) => {
                    const d = drag.current;
                    drag.current = null;
                    mark(-1);
                    if (d && marker >= 0) {
                      suppressClick.current = true;
                      e.preventDefault();
                      move(i, d.target);
                    }
                  }}
                  onClickCapture={(e) => {
                    if (suppressClick.current && e.detail) {
                      suppressClick.current = false;
                      e.stopPropagation();
                    }
                  }}
                >
                  <Popup
                    label={"Rule " + (i + 1) + " actions · Drag to reorder"}
                    className="plain handle"
                    trigger={<GripVertical />}
                  >
                    <strong>
                      Rule {i + 1} of {rules.length}
                    </strong>
                    <button disabled={!i} onClick={() => move(i, i - 1)}>
                      <ArrowUp />
                      Move up
                    </button>
                    <button
                      disabled={i === rules.length - 1}
                      onClick={() => move(i, i + 1)}
                    >
                      <ArrowDown />
                      Move down
                    </button>
                    <button
                      onClick={() =>
                        add({ ...rule, method_id: crypto.randomUUID() }, i + 1)
                      }
                    >
                      <Copy />
                      Duplicate
                    </button>
                    <button
                      className="danger"
                      onClick={() => change(rules.filter((_, j) => j !== i))}
                    >
                      <Trash2 />
                      Delete rule
                    </button>
                  </Popup>
                </span>
                <button
                  className="plain ruleName"
                  aria-expanded={active}
                  title={"Rule " + (i + 1) + " · " + summary(rule)}
                  onClick={() => expand(active ? null : id)}
                >
                  <Icon className={enabled ? "blue" : ""} />
                  <span>
                    {title}
                    {!active && <small>{summary(rule)}</small>}
                  </span>
                </button>
                <button
                  className="toggle"
                  role="switch"
                  aria-checked={enabled}
                  aria-label={"Enable " + title}
                  onClick={() => edit({ ...rule, enabled: !enabled })}
                >
                  <span />
                </button>
                <button
                  className="plain caret"
                  aria-label={active ? "Collapse rule" : "Expand rule"}
                  onClick={() => expand(active ? null : id)}
                >
                  <ChevronDown />
                </button>
              </div>
              {active && <Form rule={rule} edit={edit} />}
            </section>
          );
        })}
      </div>
      <Popup
        label="Add rule"
        className="addRule"
        trigger={
          <>
            <Plus />
            Add rule
          </>
        }
      >
        {(Object.keys(types) as Kind[]).map((k) => {
          const [title, Icon, info] = types[k];
          return (
            <button key={k} onClick={() => add(newRule(k))}>
              <Icon className="blue" />
              <span>
                {title}
                <small>{info}</small>
              </span>
            </button>
          );
        })}
      </Popup>
    </aside>
  );
}
