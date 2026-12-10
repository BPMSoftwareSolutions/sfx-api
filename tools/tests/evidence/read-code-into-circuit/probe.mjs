#!/usr/bin/env node
// leading comment
/* block */
/** doc */
import { readFile } from "node:fs";
import local from "./x.mjs";

// Reads things.
export async function readThings(a = "x", b = 2, c = true, d = [], e = {}, g = `t`, h = null, i = -1.5, j = 0.25, k = undefined, l) {
  /* inner */ const t = await readFile(a, "utf8"); // trailing
  if (!l) throw new Error("no l");
  return this.wrap(local(t, b, c, d, e, g, h, i, j, k));
}
