import { useState, useEffect } from "react";
import { invoke } from "@tauri-apps/api/core";
import {
  File,
  FileText,
  FileVideo,
  FileMusic,
  FileArchive,
  FileImage,
  Folder,
  FileSpreadsheet,
} from "lucide-react";
import type { Row } from "./common";

const cache = new Map<string, string>();
const waiting = new Set<() => void>();
let busy = 0,
  epoch = 0;
export function clearThumbs() {
  cache.clear();
  epoch++;
}
async function decode(index: number, detail: boolean, avif: boolean) {
  const data = await invoke<ArrayBuffer>("thumbnail", { index, detail });
  const blob = new Blob([data], { type: avif ? "image/avif" : "image/png" });
  if (avif) {
    const bitmap = await createImageBitmap(blob);
    const scale = Math.min(
      1,
      (detail ? 384 : 160) / Math.max(bitmap.width, bitmap.height),
    );
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(bitmap.width * scale));
    canvas.height = Math.max(1, Math.round(bitmap.height * scale));
    canvas
      .getContext("2d")!
      .drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    bitmap.close();
    return canvas.toDataURL();
  }
  return new Promise<string>((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result));
    r.onerror = reject;
    r.readAsDataURL(blob);
  });
}
function pump() {
  while (busy < 2 && waiting.size) {
    const next = waiting.values().next().value!;
    waiting.delete(next);
    next();
  }
}
export function Thumbnail({
  row,
  index,
  detail = false,
  show,
}: {
  row: Row;
  index: number;
  detail?: boolean;
  show: boolean;
}) {
  const ext = row.name.split(".").pop()!.toLowerCase();
  const photo = /^(jpg|jpeg|jfif|png|webp|gif|bmp|tif|tiff|avif|ico)$/.test(
    ext,
  );
  const key = epoch + ":" + detail + ":" + row.path;
  const [loaded, load] = useState("");
  const src = show && loaded === key ? cache.get(key) : undefined;
  useEffect(() => {
    if (!show || row.folder || !photo) return;
    if (cache.has(key)) {
      const hit = cache.get(key)!;
      cache.delete(key);
      cache.set(key, hit);
      load(key);
      return;
    }
    let active = true;
    function run() {
      busy++;
      decode(index, detail, ext === "avif")
        .catch(() => "")
        .then((value) => {
          if (active) {
            cache.set(key, value);
            if (cache.size > 192) cache.delete(cache.keys().next().value!);
            load(key);
          }
        })
        .finally(() => {
          busy--;
          pump();
        });
    }
    waiting.add(run);
    pump();
    return () => {
      active = false;
      waiting.delete(run);
    };
  }, [key, show, row.folder, photo, index, detail, ext]);
  const Icon = row.folder
    ? Folder
    : photo
      ? FileImage
      : /^(mp4|mov|avi|mkv|webm)$/.test(ext)
        ? FileVideo
        : /^(mp3|flac|wav|m4a|aac)$/.test(ext)
          ? FileMusic
          : /^(zip|rar|tar|gz|7z)$/.test(ext)
            ? FileArchive
            : /^(xls|xlsx|csv)$/.test(ext)
              ? FileSpreadsheet
              : /^(doc|docx|pdf|txt|md|rtf)$/.test(ext)
                ? FileText
                : File;
  return (
    <span
      className={
        "thumb " +
        (row.folder
          ? "folder"
          : ext === "pdf"
            ? "pdf"
            : Icon === FileSpreadsheet
              ? "sheet"
              : "")
      }
    >
      {src ? <img src={src} alt="" /> : <Icon />}
    </span>
  );
}
