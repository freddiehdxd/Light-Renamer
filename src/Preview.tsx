import {
  useMemo,
  useState,
  useRef,
  useLayoutEffect,
  type KeyboardEvent,
} from "react";
import {
  Search,
  SlidersHorizontal,
  Ellipsis,
  Folder,
  Check,
  ArrowRight,
  TriangleAlert,
  Minus,
  X,
  ArrowUp,
  ArrowDown,
  SkipForward,
  FileMinus,
  Trash2,
  RefreshCw,
  ChevronRight,
  FolderOpen,
  FilePlus2,
  LoaderCircle,
  Files,
} from "lucide-react";
import {
  IconButton,
  Option,
  Popup,
  quantity,
  noun,
  type Settings,
  type Row,
  type Status,
} from "./common";
import { Thumbnail } from "./Thumbnail";
import { Difference } from "./Difference";

const indicators = {
  Ready: Check,
  Unchanged: Minus,
  Invalid: X,
  Conflict: TriangleAlert,
  Skipped: SkipForward,
};
type Props = {
  rows: Row[];
  settings: Settings;
  busy: string;
  remove: (indices: number[] | null) => void;
  refresh: () => void;
  pick: (s: string) => void;
};
const parent = (p: string) =>
  p.slice(0, Math.max(p.lastIndexOf("\\"), p.lastIndexOf("/")));
function location(rows: Row[]) {
  const parents = new Set(rows.map((row) => parent(row.path)));
  const path = parent(rows[0]?.path || "");
  if (parents.size !== 1)
    return (
      <>
        <Files />
        {parents.size} locations
      </>
    );
  const parts = path.split(/[\\/]/).filter(Boolean).slice(-2);
  return (
    <span className="crumbs" title={path}>
      <Folder className="gold" />
      {parts.length > 1 && (
        <>
          <span>{parts[0]}</span>
          <ChevronRight />
        </>
      )}
      <span>{parts.at(-1)}</span>
    </span>
  );
}
export function Preview({
  rows,
  settings,
  busy,
  remove,
  refresh,
  pick,
}: Props) {
  const [search, query] = useState(""),
    [filter, limit] = useState("All");
  const [sort, order] = useState<{
    key: "name" | "new_name" | "status";
    dir: number;
  }>();
  const [selection, select] = useState(new Set<number>());
  const [current, focus] = useState(0),
    anchor = useRef(0);
  const [top, scroll] = useState(0),
    [height, size] = useState(0);
  const list = useRef<HTMLDivElement>(null);
  const h = settings.compact ? 36 : 54;
  const counts = useMemo(() => {
    const t = { Ready: 0, Unchanged: 0, Conflict: 0, Invalid: 0, Skipped: 0 };
    for (const r of rows) t[r.status]++;
    return t;
  }, [rows]);
  const where = useMemo(() => (rows.length ? location(rows) : null), [rows]);
  const indices = useMemo(() => {
    const q = search.toLowerCase();
    const ids = rows
      .map((_, i) => i)
      .filter(
        (i) =>
          (filter === "All" || rows[i].status === filter) &&
          (!q ||
            rows[i].name.toLowerCase().includes(q) ||
            rows[i].new_name.toLowerCase().includes(q)),
      );
    if (sort) {
      const cmp = new Intl.Collator(undefined, {
        numeric: true,
        sensitivity: "base",
      });
      ids.sort(
        (a, b) => sort.dir * cmp.compare(rows[a][sort.key], rows[b][sort.key]),
      );
    }
    return ids;
  }, [search, filter, rows, sort]);
  const filtered = indices.length !== rows.length;
  const start = Math.max(0, Math.floor(top / h) - 2);
  const active = selection.has(current)
    ? current
    : selection.values().next().value;
  const detail = active !== undefined ? rows[active] : null;
  useLayoutEffect(() => {
    const el = list.current;
    if (!el) return;
    const observer = new ResizeObserver(() => {
      size(el.clientHeight);
      scroll(el.scrollTop);
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, [!!rows.length]);
  function reset() {
    select(new Set());
    focus(0);
    anchor.current = 0;
    list.current?.scrollTo(0, 0);
  }
  useLayoutEffect(() => {
    reset();
  }, [sort, filter, search, rows.length]);
  useLayoutEffect(() => {
    if (!rows.length) {
      query("");
      limit("All");
    }
  }, [rows.length]);
  function choose(pos: number, shift: boolean, ctrl: boolean) {
    const id = indices[pos];
    if (id === undefined) return;
    focus(id);
    if (shift)
      select(
        new Set(
          indices.slice(
            Math.min(anchor.current, pos),
            Math.max(anchor.current, pos) + 1,
          ),
        ),
      );
    else {
      anchor.current = pos;
      const s = ctrl ? new Set(selection) : new Set<number>();
      if (s.has(id)) s.delete(id);
      else s.add(id);
      select(s);
    }
  }
  function keyboard(e: KeyboardEvent) {
    const index = Math.max(0, indices.indexOf(current)),
      page = Math.max(1, Math.floor(height / h));
    const targets: Record<string, number> = {
      Home: 0,
      End: indices.length - 1,
      ArrowDown: selection.size ? index + 1 : 0,
      ArrowUp: index - 1,
      PageDown: index + page,
      PageUp: index - page,
    };
    if (e.key === "Escape") select(new Set());
    else if (e.ctrlKey && e.key.toLowerCase() === "a") select(new Set(indices));
    else if (e.key === "Delete" && selection.size) remove([...selection]);
    else if (e.key in targets) {
      const pos = Math.max(0, Math.min(indices.length - 1, targets[e.key]));
      choose(pos, e.shiftKey, false);
      requestAnimationFrame(() => {
        const el = list.current;
        if (!el) return;
        if (pos * h < el.scrollTop) el.scrollTop = pos * h;
        else if ((pos + 1) * h > el.scrollTop + el.clientHeight)
          el.scrollTop = (pos + 1) * h - el.clientHeight;
      });
    } else return;
    e.preventDefault();
  }
  function heading(key: "name" | "new_name" | "status", label: string) {
    const dir = sort?.key === key ? sort.dir : 0;
    return (
      <button
        className="plain"
        title="Sort preview only"
        onClick={() =>
          order(dir === -1 ? undefined : { key, dir: dir ? -1 : 1 })
        }
      >
        {label}
        {dir === 1 ? <ArrowUp /> : dir === -1 ? <ArrowDown /> : null}
      </button>
    );
  }
  return (
    <main>
      <div className="previewHead">
        <div className="titleBlock">
          <div className="title">
            <h1>Live preview</h1>
            <span className="pill">{quantity(rows.length, noun(rows))}</span>
          </div>
          {where && <div className="location">{where}</div>}
        </div>
        <div className="tools">
          <label className="search">
            <Search />
            <input
              aria-label="Search files"
              placeholder="Search files"
              value={search}
              onChange={(e) => query(e.target.value)}
            />
            {search && (
              <IconButton
                className="plain"
                icon={X}
                label="Clear search"
                onClick={() => query("")}
              />
            )}
          </label>
          <Popup
            align="right"
            className={"icon " + (filter === "All" ? "" : "blue")}
            label="Filter preview"
            trigger={<SlidersHorizontal />}
          >
            <strong>Show in preview</strong>
            {["All", ...Object.keys(counts)].map((f) => (
              <Option key={f} checked={filter === f} onClick={() => limit(f)}>
                {f}
                <span className="end">
                  {f === "All" ? rows.length : counts[f as Status]}
                </span>
              </Option>
            ))}
          </Popup>
          <Popup
            align="right"
            className="icon"
            label="Preview actions"
            trigger={<Ellipsis />}
          >
            <button onClick={refresh}>
              <RefreshCw />
              Refresh<span className="end">F5</span>
            </button>
            <button
              disabled={!selection.size}
              onClick={() => remove([...selection])}
            >
              <FileMinus />
              Remove selected
            </button>
            <button disabled={!rows.length} onClick={() => remove(null)}>
              <Trash2 />
              Clear list
            </button>
          </Popup>
        </div>
      </div>
      {!rows.length ? (
        <div className="empty">
          <div className="illustration">
            <FolderOpen />
            <span>
              <FilePlus2 />
            </span>
          </div>
          <h2>{busy || "Drop files or folders here"}</h2>
          <p>Add files to preview your changes before renaming.</p>
          <div className="buttons">
            <button onClick={() => pick("files")}>
              <FilePlus2 />
              Add files
            </button>
            <button onClick={() => pick("folder")}>
              <Folder />
              Add folder
            </button>
          </div>
        </div>
      ) : (
        <>
          <div className={"table " + (settings.compact ? "compact" : "")}>
            <div className="grid columns">
              <span />
              {heading("name", "Original name")}
              <span />
              {heading("new_name", "New name")}
              {heading("status", "Status")}
            </div>
            <div
              className="scroll"
              ref={list}
              tabIndex={0}
              role="listbox"
              aria-label="Rename preview"
              aria-multiselectable
              onScroll={(e) => scroll(e.currentTarget.scrollTop)}
              onKeyDown={keyboard}
              onClick={() => select(new Set())}
            >
              {!indices.length && (
                <div className="nothing">
                  No matching files
                  <button
                    className="plain blue"
                    onClick={() => {
                      query("");
                      limit("All");
                    }}
                  >
                    Reset filters
                  </button>
                </div>
              )}
              <div style={{ height: indices.length * h, position: "relative" }}>
                {indices
                  .slice(start, Math.ceil((top + height) / h) + 2)
                  .map((id, j) => {
                    const row = rows[id],
                      Icon = indicators[row.status];
                    return (
                      <div
                        role="option"
                        key={id}
                        aria-selected={selection.has(id)}
                        className="grid row"
                        style={{ top: (j + start) * h, height: h }}
                        onClick={(e) => {
                          e.stopPropagation();
                          list.current?.focus();
                          choose(j + start, e.shiftKey, e.ctrlKey);
                        }}
                      >
                        <Thumbnail
                          row={row}
                          index={id}
                          show={settings.show_images}
                        />
                        <span className="filename" title={row.path}>
                          {row.name}
                        </span>
                        <ArrowRight className="direction" />
                        <span className="filename" title={row.new_name}>
                          {settings.highlight && row.name !== row.new_name ? (
                            <Difference
                              before={row.name}
                              after={row.new_name}
                            />
                          ) : (
                            row.new_name
                          )}
                        </span>
                        <span
                          className={"status " + row.status}
                          title={row.error || row.status}
                        >
                          <Icon />
                          {row.status}
                        </span>
                      </div>
                    );
                  })}
              </div>
            </div>
          </div>
          {detail && active !== undefined && (
            <div className="detail">
              <Thumbnail
                row={detail}
                index={active}
                show={settings.show_images}
                detail
              />
              <div>
                <b>
                  {selection.size > 1 ? selection.size + " selected · " : ""}
                  {detail.folder ? "Folder" : "File"} · {detail.status}
                </b>{" "}
                <span className="danger">{detail.error}</span>
                <div title={detail.path}>{detail.path}</div>
                <div title={detail.new_name}>
                  →{" "}
                  {detail.error && detail.status === "Invalid"
                    ? detail.new_name
                    : parent(detail.path) + "\\" + detail.new_name}
                </div>
              </div>
              <IconButton
                icon={FileMinus}
                label="Remove selected from list"
                onClick={() => remove([...selection])}
              />
              <IconButton
                className="plain"
                icon={X}
                label="Clear selection"
                onClick={() => select(new Set())}
              />
            </div>
          )}
          <div className="summary" role="status">
            {busy ? (
              <>
                <LoaderCircle className="spin" />
                {busy}
              </>
            ) : (
              <>
                <span>
                  <Check />
                  {counts.Ready} ready
                </span>
                {(["Unchanged", "Conflict", "Invalid", "Skipped"] as const).map(
                  (k) =>
                    counts[k] ? (
                      <span key={k} className={k}>
                        {counts[k]} {k.toLowerCase()}
                        {k === "Conflict" && counts[k] > 1 ? "s" : ""}
                      </span>
                    ) : null,
                )}
                {filtered && (
                  <span className="end">
                    Showing {indices.length} of {rows.length} · Rename applies
                    to all ready rows
                  </span>
                )}
              </>
            )}
          </div>
        </>
      )}
    </main>
  );
}
