#!/usr/bin/env node
/**
 * Copies baked monochrome copperplate-lithograph portraits and Engraved Archival
 * Guilloché blind seals from `../data/portraits/` into `web/public/portraits/`
 * so Next.js serves them statically at `/portraits/plates/<id>.webp` and
 * `/portraits/seals/seal_<letter>.svg` with zero duplication in Git.
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const webRoot = path.resolve(__dirname, "..");
const sourceDir = path.resolve(webRoot, "..", "data", "portraits");
const targetDir = path.resolve(webRoot, "public", "portraits");

function copyRecursive(src, dest) {
  fs.mkdirSync(dest, { recursive: true });
  let copied = 0;
  for (const entry of fs.readdirSync(src, { withFileTypes: true })) {
    const srcPath = path.join(src, entry.name);
    const destPath = path.join(dest, entry.name);
    if (entry.isDirectory()) {
      copied += copyRecursive(srcPath, destPath);
    } else if (entry.isFile()) {
      fs.copyFileSync(srcPath, destPath);
      copied += 1;
    }
  }
  return copied;
}

if (!fs.existsSync(sourceDir)) {
  console.warn(
    `[sync-portraits] Source directory not found: ${sourceDir} — skipping portrait copy.`,
  );
  process.exit(0);
}

fs.rmSync(targetDir, { recursive: true, force: true });
const count = copyRecursive(sourceDir, targetDir);
console.log(
  `[sync-portraits] Synced ${count} portrait & seal assets from ../data/portraits -> public/portraits`,
);
