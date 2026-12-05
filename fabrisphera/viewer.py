"""Offline system map viewer. Backlink index adapted from ICM Architect (MIT)."""

import json
import os
from urllib.parse import quote


def render(graph, roots, from_dir=None):
    nodes = []
    for node in graph["nodes"]:
        repo = node["repo"]
        href = None
        if from_dir is not None and node["mode"] in {"100644", "100755"}:
            href = "./" + quote(os.path.relpath(roots[repo] / node["path"], from_dir))
        nodes.append({**node, "href": href})
    # Escape script end tags and keep every dynamic DOM value in textContent.
    payload = json.dumps({**graph, "nodes": nodes}, ensure_ascii=True, sort_keys=True)
    return PAGE.replace("__SYSTEM_MAP__", payload.replace("<", r"\u003c"))


PAGE = """<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Fabrisphera by Doppiari · Engineering map</title>
<style>
  :root { color-scheme: dark; font: 16px system-ui; background: #101318; color: #e4e9f1 }
  body { margin: 0 auto; padding: 2rem; max-width: 90rem }
  header { border-bottom: 1px solid #444d5e; padding-bottom: 1rem }
  h1 { font-weight: 600; margin: 0 0 .4rem } h2 { font-size: 1.15rem }
  a { color: #99c5ff } p, summary { line-height: 1.5 }
  input, select, button { font: inherit; margin: .25rem; padding: .3rem .6rem }
  main { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 2rem }
  details { margin: .4rem 0 } summary { cursor: pointer }
  li { margin: .3rem 0; overflow-wrap: anywhere } button { cursor: pointer }
  .path { font: .85rem ui-monospace, monospace; overflow-wrap: anywhere; text-align: left }
  #inventory { max-height: 72vh; overflow: auto } [hidden] { display: none }
  @media (max-width: 760px) { body { padding: .8rem } main { grid-template-columns: 1fr } }
</style>
<header>
  <h1>Fabrisphera by Doppiari · Engineering map</h1>
  <p id="revisions"></p>
  <label>Search files <input id="query" type="search"></label>
  <label>Repository <select id="repo"><option value="">All</option></select></label>
  <label>Task <select id="route"><option value="">All files</option></select></label>
  <label><input id="impact" type="checkbox"> Impact of selected file</label>
</header>
<main>
  <section aria-label="Repository files"><p id="count" role="status"></p><div id="inventory"></div></section>
  <section aria-label="Selection"><h2 id="title">Select a file</h2><div id="detail"></div></section>
</main>
<script type="application/json" id="data">__SYSTEM_MAP__</script>
<script>
"use strict";
const map = JSON.parse(document.getElementById("data").textContent);
const get = id => document.getElementById(id);
function add(parent, tag, value) {
  const item = document.createElement(tag);
  item.textContent = value;
  parent.append(item);
  return item;
}
const index = new Map(map.nodes.map(node => [node.id, node]));
const inbound = new Map(), outbound = new Map();
for (const edge of map.edges) {
  if (!inbound.has(edge.to)) inbound.set(edge.to, []);
  if (!outbound.has(edge.from)) outbound.set(edge.from, []);
  inbound.get(edge.to).push(edge);
  outbound.get(edge.from).push(edge);
}
document.querySelector("h1").textContent = map.name + " · Engineering map";
get("revisions").textContent = Object.entries(map.repositories)
  .map(([id, state]) => id + " " + state.head.slice(0, 10) + (state.dirty ? " (working changes)" : "")).join(" · ");
for (const key of Object.keys(map.repositories)) add(get("repo"), "option", key).value = key;
for (const [key, route] of Object.entries(map.routes)) add(get("route"), "option", route.summary).value = key;
const fields = ["inputs", "sources", "contracts", "checks", "gates", "evidence"];
let selected = "";
function select(id) {
  selected = id;
  detail();
  inventory();
  get("title").focus();
}
function fileButton(parent, ref) {
  if (!index.has(ref)) return add(parent, "span", ref + " (checkout absent)");
  const button = add(parent, "button", ref);
  button.className = "path";
  button.addEventListener("click", () => select(ref));
  return button;
}
function closure(id) {
  const queue = [id], seen = new Set(queue);
  for (const target of queue) {
    for (const edge of inbound.get(target) || []) {
      if (seen.has(edge.from)) continue;
      seen.add(edge.from);
      queue.push(edge.from);
    }
  }
  return seen;
}
function inventory() {
  const out = get("inventory");
  out.replaceChildren();
  const repo = get("repo").value;
  const route = map.routes[get("route").value];
  const routed = route ? new Set(fields.flatMap(field => route[field])) : null;
  const query = get("query").value.trim().toLowerCase();
  const impact = get("impact").checked && selected ? closure(selected) : null;
  const groups = new Map();
  let count = 0;
  for (const node of map.nodes) {
    if ((repo && repo !== node.repo) || (routed && !routed.has(node.id)) ||
        (impact && !impact.has(node.id)) || !node.id.toLowerCase().includes(query)) continue;
    const label = node.repo + " · " + node.group;
    if (!groups.has(label)) {
      const group = add(out, "details", "");
      add(group, "summary", label);
      group.open = Boolean(query || routed || impact);
      groups.set(label, add(group, "ul", ""));
    }
    const button = fileButton(add(groups.get(label), "li", ""), node.id);
    button.setAttribute("aria-pressed", String(node.id === selected));
    count++;
  }
  get("count").textContent = count + " matching files";
}
function detail() {
  const out = get("detail");
  out.replaceChildren();
  const node = index.get(selected);
  const route = map.routes[get("route").value];
  get("title").textContent = node ? node.id : (route ? route.summary : "Select a file");
  get("title").tabIndex = -1;
  if (node) {
    if (node.href) add(out, "a", "Open local file").href = node.href;
    for (const [name, relations, key] of [
      ["Depends on", outbound, "to"], ["Used by", inbound, "from"]
    ]) {
      add(out, "h3", name);
      const list = add(out, "ul", "");
      for (const edge of relations.get(selected) || []) {
        const item = add(list, "li", edge.kind + " ");
        fileButton(item, edge[key]);
        if (edge.test) fileButton(item, edge.test);
      }
      if (!list.childElementCount) add(list, "li", "No mapped relationship");
    }
  }
  if (route) {
    for (const field of fields) {
      if (!route[field].length) continue;
      add(out, "h3", field[0].toUpperCase() + field.slice(1));
      const list = add(out, "ul", "");
      for (const ref of route[field]) fileButton(add(list, "li", ""), ref);
    }
  }
}
get("query").addEventListener("input", inventory);
for (const id of ["repo", "impact"]) get(id).addEventListener("change", inventory);
get("route").addEventListener("change", () => { detail(); inventory(); });
inventory();
</script>
</html>
"""
