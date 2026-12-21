import { useState, useEffect, useRef, useMemo } from "react";
import { createRoot } from "react-dom/client";
import { invoke } from "@tauri-apps/api/core";
import { getCurrentWindow, LogicalSize } from "@tauri-apps/api/window";
import {
  Layers,
  ChevronDown,
  CloudCheck,
  CloudAlert,
  FilePlus2,
  Folder,
  Settings as Gear,
  Minus,
  Square,
  X,
  Copy,
  ArrowRight,
  Undo2,
  Save,
  FolderOpen,
  LoaderCircle,
  PanelLeft,
  Check,
} from "lucide-react";
import {
  IconButton,
  Popup,
  Option,
  Select,
  Dialog,
  noun,
  quantity,
  type Message,
  type Settings,
  type Rule,
  type Plan,
} from "./common";
import { Rules } from "./Rules";
import { Preview } from "./Preview";
import { clearThumbs } from "./Thumbnail";
import logo from "./logo.svg";
import "./style.css";

const win = getCurrentWindow();
const defaults: Settings = {
  mode: "System",
  sidebar: true,
  highlight: true,
  compact: false,
  show_images: true,
};
type Startup = {
  settings: Settings;
  methods: Rule[];
  undo: number;
  issues: string[];
  saved: boolean;
};
type Outcome = {
  undo: number;
  report: { count: number; skipped: number; errors: string[] };
};
function App({ initial }: { initial: Startup }) {
  const [settings, setSettings] = useState({
    ...defaults,
    ...initial.settings,
  });
  const [rules, setRules] = useState(initial.methods),
    [version, resetRules] = useState(0);
  const [recursive, recurse] = useState(true),
    [folders, include] = useState(false);
  const [collision, policy] = useState("Flag conflict");
  const [plan, setPlan] = useState<Plan>({ rows: [], revision: 0 });
  const [undo, setUndo] = useState(initial.undo),
    [saved, status] = useState(initial.saved ? "Saved" : "");
  const [busy, lock] = useState(""),
    [pending, wait] = useState(false),
    [cooldown, cool] = useState(false);
  const [drag, drop] = useState(false),
    [maximized, max] = useState(false);
  const [message, notify] = useState<Message | null>(
    initial.issues.length
      ? {
          title: "Could not restore everything",
          body: initial.issues.join("\n"),
        }
      : null,
  );
  const [result, show] = useState("");
  const dirty = useRef<{ methods?: Rule[]; settings?: Settings }>({});
  const saves = useRef(Promise.resolve()),
    saveTimer = useRef<number>(0),
    toastTimer = useRef<number>(0);
  const generation = useRef(0),
    timer = useRef<number>(0),
    working = useRef(false);
  const current = useRef({ rules, collision });
  current.current = { rules, collision };
  const inFlight = useRef(Promise.resolve());
  function error(e: unknown) {
    notify({ title: "Light Renamer", body: String(e) });
  }
  function toast(text: string) {
    show(text);
    clearTimeout(toastTimer.current);
    toastTimer.current = window.setTimeout(() => show(""), 6000);
  }
  async function flush() {
    clearTimeout(saveTimer.current);
    const data = dirty.current;
    if (!data.methods && !data.settings) return saves.current;
    dirty.current = {};
    saves.current = saves.current
      .catch(() => {})
      .then(async () => {
        try {
          await invoke("persist", data);
          if (!Object.keys(dirty.current).length) status("Saved");
        } catch (e) {
          dirty.current = { ...data, ...dirty.current };
          status("Save failed");
          throw e;
        }
      });
    return saves.current;
  }
  function save(data: typeof dirty.current) {
    Object.assign(dirty.current, data);
    status("Saving…");
    clearTimeout(saveTimer.current);
    saveTimer.current = window.setTimeout(() => flush().catch(error), 400);
  }
  function view(changes: Partial<Settings>) {
    const updated = { ...settings, ...changes };
    setSettings(updated);
    save({ settings: updated });
  }
  function schedule(methods = rules, mode = collision, delay = 0) {
    const token = ++generation.current;
    clearTimeout(timer.current);
    wait(true);
    timer.current = window.setTimeout(() => {
      inFlight.current = inFlight.current.then(async () => {
        if (token !== generation.current) return;
        try {
          const next = await invoke<Plan>("preview", {
            methods,
            collision: mode,
          });
          if (token === generation.current) setPlan(next);
        } catch (e) {
          if (token === generation.current) {
            setPlan({ rows: [], revision: 0 });
            error(e);
          }
        } finally {
          if (token === generation.current) wait(false);
        }
      });
    }, delay);
  }
  function edit(methods: Rule[]) {
    setRules(methods);
    save({ methods });
    schedule(methods, collision, 180);
    show("");
  }
  async function task(label: string, run: () => Promise<void>) {
    if (working.current) return;
    working.current = true;
    lock(label);
    show("");
    try {
      await run();
    } catch (e) {
      error(e);
    } finally {
      working.current = false;
      lock("");
    }
  }
  function refresh() {
    clearThumbs();
    schedule(current.current.rules, current.current.collision);
  }
  function pick(source: string) {
    void task("Adding files…", async () => {
      const n = await invoke<number | null>("import_items", {
        source,
        recursive,
        folders,
      });
      if (n === 0) toast("No new files or folders were added");
      if (n !== null) refresh();
    });
  }
  function remove(indices: number[] | null) {
    void task("Updating list…", async () => {
      await invoke("remove_items", { indices });
      refresh();
    });
  }
  function preset(load: boolean) {
    void task(load ? "Loading preset…" : "Saving preset…", async () => {
      const methods = await invoke<Rule[] | null>("preset", {
        methods: load ? null : rules,
      });
      if (!methods) return;
      if (load) {
        edit(methods);
        resetRules((v) => v + 1);
      } else save({ methods: rules });
      await flush();
      toast(load ? "Preset loaded" : "Preset saved");
    });
  }
  function batch(reverse: boolean) {
    if (pending || cooldown || working.current || !plan.revision) return;
    void task(reverse ? "Undoing changes…" : "Renaming…", async () => {
      const { report, undo } = await invoke<Outcome>("batch", {
        revision: plan.revision,
        undo: reverse,
      });
      setUndo(undo);
      cool(true);
      window.setTimeout(() => cool(false), 500);
      refresh();
      const text =
        (reverse ? "Restored " : "Renamed ") +
        quantity(report.count, "item") +
        (report.skipped ? " · " + report.skipped + " skipped" : "");
      if (report.errors.length)
        notify({ title: text, body: report.errors.join("\n") });
      else toast(text);
    });
  }
  function askUndo() {
    notify({
      title: "Undo last batch?",
      body:
        "Restore the original names of " +
        quantity(undo, "item") +
        " from the last batch?",
      action: "Undo",
      accept: () => batch(true),
    });
  }
  const handlers = useRef({ pick });
  handlers.current = { pick };
  useEffect(() => {
    schedule();
    const events = [
      win.onDragDropEvent(({ payload }) => {
        drop(payload.type === "enter" || payload.type === "over");
        if (payload.type === "drop" && !document.querySelector("dialog[open]"))
          handlers.current.pick("drop");
      }),
      win.onResized(async () => max(await win.isMaximized())),
      win.onCloseRequested(async (e) => {
        e.preventDefault();
        if (working.current) return;
        try {
          await flush();
          await win.destroy();
        } catch (e) {
          notify({
            title: "Unsaved changes",
            body: String(e),
            action: "Close without saving",
            accept: () => void win.destroy(),
          });
        }
      }),
    ];
    return () => {
      for (const p of events) void p.then((f) => f());
    };
  }, []);
  useEffect(() => {
    const dark = matchMedia("(prefers-color-scheme: dark)");
    const apply = () =>
      document.documentElement.classList.toggle(
        "dark",
        settings.mode === "Dark" ||
          (settings.mode === "System" && dark.matches),
      );
    apply();
    dark.addEventListener("change", apply);
    return () => dark.removeEventListener("change", apply);
  }, [settings.mode]);
  useEffect(() => {
    function shortcut(e: KeyboardEvent) {
      if (e.key === "F5") {
        e.preventDefault();
        if (!message && !busy) refresh();
        return;
      }
      if (!e.ctrlKey || message || busy) return;
      switch (e.key.toLowerCase()) {
        case "o":
          pick("files");
          break;
        case "s":
          preset(false);
          break;
        case "b":
          view({ sidebar: !settings.sidebar });
          break;
        default:
          return;
      }
      e.preventDefault();
    }
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  });
  const ready = useMemo(
    () => plan.rows.filter((r) => r.status === "Ready"),
    [plan.rows],
  );
  const locked = !!busy || pending || cooldown || !plan.revision;
  return (
    <>
      <header data-tauri-drag-region>
        <div className="brand" data-tauri-drag-region>
          <img src={logo} alt="" />
          Light Renamer
        </div>
        <i />
        <Popup
          label="Presets"
          className="plain presets"
          trigger={
            <>
              <Layers />
              Presets
              <ChevronDown />
            </>
          }
        >
          <button onClick={() => preset(true)}>
            <FolderOpen />
            Load preset…
          </button>
          <button onClick={() => preset(false)}>
            <Save />
            Save preset as…<span className="end">Ctrl+S</span>
          </button>
        </Popup>
        {saved && (
          <>
            <i className="saved" />
            <span className="saved" role="status">
              {saved === "Saved" ? (
                <CloudCheck />
              ) : saved === "Saving…" ? (
                <LoaderCircle className="spin" />
              ) : (
                <CloudAlert />
              )}
              {saved}
            </span>
          </>
        )}
        <div className="spacer" data-tauri-drag-region />
        <div className="buttons" inert={!!busy}>
          <button onClick={() => pick("files")} title="Add files (Ctrl+O)">
            <FilePlus2 />
            Add files
          </button>
          <div className="split">
            <button onClick={() => pick("folder")}>
              <Folder />
              Add folder
            </button>
            <Popup
              label="Folder options"
              align="right"
              trigger={<ChevronDown />}
            >
              <strong>When adding folders</strong>
              <Option checked={recursive} onClick={() => recurse(!recursive)}>
                Scan subfolders
              </Option>
              <Option checked={folders} onClick={() => include(!folders)}>
                Include folders for renaming
              </Option>
            </Popup>
          </div>
          <Popup
            label="Settings"
            align="right"
            className="icon"
            trigger={<Gear />}
          >
            <strong>Appearance</strong>
            {["System", "Light", "Dark"].map((mode) => (
              <Option
                key={mode}
                checked={mode === settings.mode}
                onClick={() => view({ mode })}
              >
                {mode}
              </Option>
            ))}
            <hr />
            <strong>View</strong>
            {(
              [
                ["sidebar", "Show rules"],
                ["compact", "Compact rows"],
                ["highlight", "Highlight changes"],
                ["show_images", "Image thumbnails"],
              ] as const
            ).map(([k, title]) => (
              <Option
                key={k}
                checked={settings[k]}
                onClick={() => view({ [k]: !settings[k] })}
              >
                {title}
                {k === "sidebar" && <span className="end">Ctrl+B</span>}
              </Option>
            ))}
          </Popup>
        </div>
        <i />
        <div className="window">
          <IconButton
            label="Minimize"
            icon={Minus}
            onClick={() => void win.minimize()}
          />
          <IconButton
            label={maximized ? "Restore" : "Maximize"}
            icon={maximized ? Copy : Square}
            onClick={() => void win.toggleMaximize()}
          />
          <IconButton label="Close" icon={X} onClick={() => void win.close()} />
        </div>
      </header>
      <div className="workspace" inert={!!busy}>
        {settings.sidebar ? (
          <Rules key={version} rules={rules} change={edit} />
        ) : (
          <IconButton
            label="Show rules"
            icon={PanelLeft}
            className="reveal"
            onClick={() => view({ sidebar: true })}
          />
        )}
        <Preview
          rows={plan.rows}
          settings={settings}
          busy={busy}
          pick={pick}
          remove={remove}
          refresh={refresh}
        />
      </div>
      <footer>
        <label inert={!!busy}>
          If name exists
          <Select
            label="If name exists"
            value={collision}
            options={["Flag conflict", "Append counter", "Skip"]}
            onChange={(v) => {
              policy(v);
              schedule(rules, v);
            }}
          />
        </label>
        <div className="spacer" />
        <div className="result" role="status">
          {busy ? (
            <>
              <LoaderCircle className="spin" />
              {busy}
            </>
          ) : result ? (
            <>
              <Check />
              {result}
            </>
          ) : null}
        </div>
        <button
          className="plain undo"
          disabled={locked || !undo}
          onClick={askUndo}
        >
          <Undo2 />
          Undo
        </button>
        <button
          className="primary rename"
          disabled={locked || !ready.length}
          title="Immediately rename all ready items, including filtered rows"
          onClick={() => batch(false)}
        >
          Rename {quantity(ready.length, noun(ready))}
          <ArrowRight />
        </button>
      </footer>
      {drag && (
        <div className="drop">
          <FolderOpen />
          Release to add files and folders
        </div>
      )}
      {message && <Dialog message={message} close={() => notify(null)} />}
    </>
  );
}
async function start() {
  try {
    const initial = await invoke<Startup>("startup");
    const width = Math.max(970, Math.min(1240, screen.availWidth - 40));
    const height = Math.max(570, Math.min(774, screen.availHeight - 44));
    await win.setSize(new LogicalSize(width, height));
    await win.center();
    createRoot(document.getElementById("root")!).render(
      <App initial={initial} />,
    );
  } catch (e) {
    document.body.textContent = "Light Renamer could not start. " + String(e);
  } finally {
    await win.show();
  }
}
void start();
